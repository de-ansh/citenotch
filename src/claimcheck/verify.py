"""Claim-level verification: does the cited case exist, say this, and support this?

Three checks, cheapest and most certain first:
  1. Existence and identity: the citation resolves to a case in the corpus, and the name matches.
  2. Quotes: every quoted passage must appear word-for-word in the cited case (punctuation, case, bracketed
     alterations and ellipses are ignored; a single changed word is a mismatch).
  3. Proposition: the non-quoted claim must be supported by a passage of the cited case. The default judge
     is lexical and deliberately conservative; plug in a stronger judge (e.g. a retrieval-grounded LLM) via
     the `PropositionJudge` protocol. Whatever judge is used, it only ever sees passages from the cited case.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Protocol

from .audit import AuditLog
from .corpus import BM25, Case, Corpus, find_subsequence, name_similarity
from .extract import extract_claims, find_citations, find_unchecked
from .models import SEVERITY, CitationCandidate, Claim, Finding, QuoteChange, Report, Status, normalise_reporter
from .textutil import content_stems, has_negation, word_excerpt, words

NEAR_MATCH = 0.8  # word similarity above which a quote counts as altered rather than invented
NAME_MATCH = 0.6  # below this the case name is doubtful; below 0.5 it is a different case
MIN_STEMS_WITH_QUOTE = 5  # content words of non-quoted text needed before it is judged as a proposition
_ELLIPSIS = re.compile(r"\s*(?:\[\s*\.\.\.\s*\]|\.\.\.|…)\s*")


# A word-overlap score can hide these substitutions when the neighboring wording is identical.
_MATERIAL_OPPOSITES = (
    ({"must", "shall"}, {"may", "can"}),
    ({"enforceable"}, {"unenforceable"}),
    ({"admissible"}, {"inadmissible"}),
    ({"constitutional"}, {"unconstitutional"}),
)


def _material_difference(proposition: str, passage: str) -> tuple[str, str] | None:
    source = words(passage)
    claim = words(proposition)
    for index, term in enumerate(claim):
        for left, right in _MATERIAL_OPPOSITES:
            if term not in left | right:
                continue
            opposite = right if term in left else left
            same_meaning = left if term in left else right
            before = claim[max(0, index - 2):index]
            after = claim[index + 1:index + 3]
            if len(before) + len(after) < 3:
                continue
            aligned = {
                source[i] for i in range(len(before), len(source) - len(after))
                if source[i - len(before):i] == before and source[i + 1:i + 1 + len(after)] == after
            }
            conflicting = aligned & opposite
            if conflicting and not aligned & same_meaning:
                return term, min(conflicting)
    return None


@dataclass
class Judgement:
    status: Status
    confidence: float
    reason: str
    evidence: list[str]


class PropositionJudge(Protocol):
    def judge(self, proposition: str, case: Case) -> Judgement | None:
        """Return None to abstain (e.g. proposition too short to judge)."""


class LexicalJudge:
    """Content-word coverage of the proposition by the best passage, with a polarity (negation) check.

    Known limits: cannot detect subtle legal reversals that keep the same words and polarity, and cannot
    judge paraphrase that shares few words with the source. Treat 'verified' from this judge as 'consistent
    with the source text', not 'legally correct'.
    """

    def __init__(self, support: float = 0.6, unsupported: float = 0.35, min_terms: int = 3):
        self.support, self.unsupported, self.min_terms = support, unsupported, min_terms
        self._bm25: dict[str, BM25] = {}

    def judge(self, proposition: str, case: Case) -> Judgement | None:
        stems = set(content_stems(proposition))
        if len(stems) < self.min_terms:
            return None
        if case.id not in self._bm25:
            self._bm25[case.id] = BM25(case.passages)
        j = self._best(proposition, stems, self._bm25[case.id])
        if j.status is not Status.VERIFIED and case.submissions:
            argued = self._best(proposition, stems, BM25(case.submission_passages))
            if argued.status is Status.VERIFIED:
                why = "found only where the judgment records counsel's submissions, not in the Court's own reasoning"
                return Judgement(Status.NEEDS_REVIEW, 0.6, why, argued.evidence)
        return j

    def _best(self, proposition: str, stems: set[str], bm: BM25) -> Judgement:
        # BM25 shortlists; coverage decides.
        best_cov, best_passage = 0.0, ""
        for _, passage in bm.top(proposition, k=5):
            cov = len(stems & set(content_stems(passage))) / len(stems)
            if cov > best_cov:
                best_cov, best_passage = cov, passage
        ev = [best_passage] if best_passage else []
        if best_cov < self.unsupported:
            return Judgement(
                Status.PROPOSITION_UNSUPPORTED,
                min(1.0, 1 - best_cov),
                f"no passage in the cited case covers this proposition (best coverage {best_cov:.0%})",
                ev,
            )
        if has_negation(proposition) != has_negation(best_passage):
            return Judgement(
                Status.NEEDS_REVIEW,
                0.6,
                "wording matches the cited case but the polarity differs (possible reversal of the holding)",
                ev,
            )
        if best_cov < self.support:
            return Judgement(
                Status.NEEDS_REVIEW, 0.5, f"only partly supported by the cited case (coverage {best_cov:.0%})", ev
            )
        difference = _material_difference(proposition, best_passage)
        if difference:
            brief_word, source_word = difference
            return Judgement(
                Status.NEEDS_REVIEW, 0.6,
                f"the brief uses '{brief_word}' where the matching passage uses '{source_word}'. Review the wording in context.",
                ev,
            )
        return Judgement(Status.VERIFIED, best_cov, f"supported by a passage in the cited case ({best_cov:.0%})", ev)


def _candidate(case: Case) -> CitationCandidate:
    return CitationCandidate(case.name, case.court, case.year, case.citations)


class Verifier:
    def __init__(self, corpus: Corpus, judge: PropositionJudge | None = None, audit: AuditLog | None = None):
        self.corpus = corpus
        self.judge = judge or LexicalJudge()
        self.audit = audit

    # -- public API ---------------------------------------------------------------------------------
    def check_text(self, text: str, *, coverage_warnings: list[str] | None = None) -> Report:
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        claims = extract_claims(text)
        findings = [self.check_claim(c) for c in claims]
        note = self.corpus.note()
        unchecked = find_unchecked(text)
        if not claims:
            note += " No supported citations were found in the text, so nothing was verified."
        report = Report(
            doc_sha256=digest, findings=findings, corpus_note=note, unchecked=unchecked,
            coverage_warnings=coverage_warnings or [], corpus_sha256=self.corpus.snapshot_sha256,
        )
        if self.audit:
            self.audit.append(
                "document_checked",
                {
                    "doc_sha256": digest, "corpus_sha256": report.corpus_sha256, "claims": len(claims), "unchecked": unchecked, "worst": report.worst.value,
                    **({"coverage_warnings": coverage_warnings} if coverage_warnings else {}),
                },
            )
            for f in findings:
                self.audit.append(
                    "finding",
                    {
                        "doc_sha256": digest,
                        "citation": f.claim.citation.raw,
                        "status": f.status.value,
                        "confidence": round(f.confidence, 3),
                        "reason": f.reason,
                    },
                )
        return report

    def check_claim(self, claim: Claim) -> Finding:
        c = claim.citation
        case = self.corpus.lookup(c.key, c.case_name)
        if case is None:
            named = self.corpus.find_by_name(c.case_name, threshold=0.8)
            if named is not None:
                reporter = normalise_reporter(c.reporter)
                if not any(k.split()[-2] == reporter for k in named.citations):
                    return Finding(
                        claim,
                        Status.NEEDS_REVIEW,
                        0.5,
                        f"'{named.name}' is in the corpus, but the corpus has no official {c.reporter} citation for it, "
                        f"so '{c.volume} {c.reporter} {c.page}' cannot be confirmed",
                        [named.name],
                        citation_candidates=[_candidate(named)],
                    )
                return Finding(
                    claim,
                    Status.CITATION_MISMATCH,
                    0.85,
                    f"a case named '{named.name}' exists in the corpus, but not at '{c.volume} {c.reporter} {c.page}'",
                    [named.name],
                    citation_candidates=[_candidate(named)],
                )
            return Finding(
                claim,
                Status.NOT_FOUND,
                0.7,
                f"'{c.volume} {c.reporter} {c.page}' is not in the corpus and no case with this name was found",
            )
        if not c.case_name and len(self.corpus.at(c.key)) > 1:
            matches = self.corpus.at(c.key)
            return Finding(
                claim, Status.NEEDS_REVIEW, 0.5, "several cases share this citation and no case name was given",
                [match.name for match in matches], citation_candidates=[_candidate(match) for match in matches],
            )
        similarity = 1.0
        if c.case_name and not case.matches_published_name(c.key, c.case_name):
            similarity = name_similarity(c.case_name, case.name)
        if similarity < 0.5:
            return Finding(
                claim,
                Status.CITATION_MISMATCH,
                0.9,
                f"'{c.volume} {c.reporter} {c.page}' resolves to '{case.name}', not '{c.case_name}'",
                [case.name],
                citation_candidates=[_candidate(case)],
            )

        finding = self._check_resolved_claim(claim, case, similarity)
        if similarity >= NAME_MATCH:
            finding.source = case.judgment_source(finding.evidence, matched_key=c.key)
        return finding

    def _check_resolved_claim(self, claim: Claim, case: Case, similarity: float) -> Finding:
        c = claim.citation
        findings: list[Finding] = []
        if similarity < NAME_MATCH:
            why = f"'{c.volume} {c.reporter} {c.page}' resolves to '{case.name}', which only partly matches '{c.case_name}'"
            findings.append(Finding(claim, Status.NEEDS_REVIEW, 0.5, why, [case.name]))
        matched_evidence: list[str] = []
        for q in claim.quotes:
            f = self._check_quote(claim, q, case, matched_evidence)
            if f:
                findings.append(f)
        # When a claim contains quotes, the quote is the thing being attributed and is checked above. Only judge
        # the surrounding words if they make a substantive assertion of their own; short lead-ins such as
        # "the governing standard is clear" are not propositions.
        prop = claim.proposition
        if claim.quotes and len(content_stems(prop)) < MIN_STEMS_WITH_QUOTE:
            prop = ""
        j = self.judge.judge(prop, case)
        if j is not None and j.status is not Status.VERIFIED:
            findings.append(Finding(claim, j.status, j.confidence, j.reason, j.evidence))
        if findings:
            return max(findings, key=lambda f: SEVERITY[f.status])
        if j is not None:
            return Finding(claim, Status.VERIFIED, j.confidence, j.reason,
                           list(dict.fromkeys(j.evidence + matched_evidence)))
        if not c.case_name and not claim.quotes:
            return Finding(
                claim, Status.NEEDS_REVIEW, 0.5, f"resolves to '{case.name}', but no case name or claim was given to check"
            )
        if not any(len(words(seg)) >= 3 for q in claim.quotes for seg in _ELLIPSIS.split(q)):
            return Finding(claim, Status.CITATION_EXISTS, 0.6, "the citation is the named case, but no claim or quote was checked")
        return Finding(claim, Status.VERIFIED, 0.9, "quote matches the cited case word for word",
                       list(dict.fromkeys(matched_evidence)))

    # -- quotes -------------------------------------------------------------------------------------
    def _check_quote(self, claim: Claim, quote: str, case: Case, matched_evidence: list[str]) -> Finding | None:
        anchors = [tokens for s in _ELLIPSIS.split(quote) if (tokens := words(s))]
        segments = [s for s in anchors if len(s) >= 3]
        if not segments:
            return None
        argued_only = False
        excerpts: list[tuple[int, str]] = []
        for seg in segments:
            ratio, diff, evidence, window = 1.0, [], "", seg
            start = find_subsequence(case.tokens, seg)
            if start < 0:
                ratio, diff, evidence, window = _near_match(case, seg)
            if ratio >= NEAR_MATCH and not diff:
                # Don't select a passage when the same token sequence occurs more than once.
                if start >= 0 and find_subsequence(case.tokens, seg, start=start + 1) < 0:
                    excerpt = word_excerpt(case.text, start, seg)
                    if excerpt:
                        excerpts.append((start, excerpt))
                argued_only = argued_only or (
                    bool(case.submissions)
                    and find_subsequence(words(case.court_text), window) < 0
                    and find_subsequence(words(case.submissions), window) >= 0
                )
                continue
            other = self.corpus.find_exact_text(seg, exclude=case)
            if other is not None and _cites(other, case):
                why = (
                    f"not found word for word in the corpus copy of the cited case, but '{other.name}', which cites it, has these words "
                    "and may be quoting it; compare with the original"
                )
                return Finding(claim, Status.NEEDS_REVIEW, 0.5, why, [evidence] if evidence else [])
            if other is not None and ratio < NEAR_MATCH:
                return Finding(
                    claim,
                    Status.QUOTE_MISMATCH,
                    0.9,
                    f"quoted text appears in '{other.name}', not in the cited case",
                    [other.name],
                )
            if ratio >= NEAR_MATCH:
                return Finding(
                    claim,
                    Status.QUOTE_MISMATCH,
                    min(0.95, ratio),
                    "near match to the cited case with altered wording: " + "; ".join(change.describe() for change in diff),
                    [evidence],
                    quote_changes=diff,
                )
            return Finding(claim, Status.QUOTE_MISMATCH, 0.85, "quoted text not found in the cited case", [evidence] if evidence else [])
        passages = [passage for _, passage in sorted(set(excerpts))]
        if argued_only:
            why = "quoted words appear only where the judgment records counsel's submissions, not in the Court's own reasoning"
            return Finding(claim, Status.NEEDS_REVIEW, 0.6, why, passages)
        if len(anchors) > 1 and not _in_quote_order(case.tokens, anchors):
            if all(find_subsequence(case.tokens, anchor) >= 0 for anchor in anchors):
                return Finding(
                    claim, Status.QUOTE_MISMATCH, 0.9,
                    "the quoted parts exist in the corpus copy, but not in that order as separate passages",
                    passages,
                )
            return Finding(
                claim, Status.NEEDS_REVIEW, 0.6,
                "could not confirm the order of the quoted parts around the ellipsis in the corpus copy; check the original",
                passages,
            )
        matched_evidence.extend(passages)
        return None


def _in_quote_order(tokens: list[str], anchors: list[list[str]]) -> bool:
    """Look for non-overlapping anchors. The earliest match leaves the most room for later anchors."""
    after = 0
    for anchor in anchors:
        start = find_subsequence(tokens, anchor, start=after)
        if start < 0:
            return False
        after = start + len(anchor)
    return True


def _ratio_bounds(toks: list[str], seg: list[str], length: int):
    """For each window of `length` words, the highest SequenceMatcher ratio it could have (shared words, any order)."""
    need = Counter(seg)
    have: Counter = Counter()
    shared = 0
    total = min(length, len(toks)) + len(seg)
    for end, t in enumerate(toks):
        if t in need:
            have[t] += 1
            shared += have[t] <= need[t]
        if end >= length:
            old = toks[end - length]
            if old in need:
                shared -= have[old] <= need[old]
                have[old] -= 1
        if end >= length - 1 or end == len(toks) - 1:
            yield 2 * shared / total


def _cites(other: Case, case: Case) -> bool:
    keys = {*case.citations, *case.aliases}
    return any(c.key in keys for c in find_citations(other.text))


_NUMBERED = frozenset("section sections clause article rule order part schedule para paragraph no nos sub".split())


def _scan_noise(toks: list[str], a0: int, a1: int, got: list[str]) -> bool:
    """A difference the PDF made, not the filing: a word split or joined, a margin letter inside the line, or house style."""
    src = toks[a0:a1]
    if "".join(src) == "".join(got):
        return True
    # Reporters print the same judgment as "para 4" or "paragraph 4", and "Respondent 3" or "Respondent No. 3".
    if [src, got] in ([["para"], ["paragraph"]], [["paragraph"], ["para"]]):
        return True
    after = toks[a1] if a1 < len(toks) else ""
    if after.isdigit() and not got and src in (["no"], ["nos"]):
        return True
    # A lone letter after "section", "clause" or a number is part of a reference, so it is not skipped.
    before = toks[a0 - 1] if a0 else ""
    return not got and len(src) == 1 and src[0] in set("abcdefgh") and before not in _NUMBERED and not before.isdigit()


def _differences(toks: list[str], start: int, length: int, seg: list[str]) -> tuple[list[str], list[QuoteChange]]:
    """The source words aligned with the quote, and how they really differ. Margin letters lengthen the source, so a
    few wider windows are tried and the one with the fewest differences wins."""
    best: tuple[list[str], list[QuoteChange]] | None = None
    for left in range(4):
        for right in range(4):
            a = max(0, start - left)
            window = toks[a : start + length + right]
            ops = SequenceMatcher(None, window, seg, autojunk=False).get_opcodes()
            lo = ops[0][2] if ops[0][0] == "delete" else 0
            hi = ops[-1][1] if ops[-1][0] == "delete" else len(window)
            diff = [
                QuoteChange(" ".join(window[a0:a1]), " ".join(seg[b0:b1]))
                for tag, a0, a1, b0, b1 in ops
                if tag != "equal" and lo <= a0 and a1 <= hi and not _scan_noise(window, a0, a1, seg[b0:b1])
            ]
            if best is None or len(diff) < len(best[1]):
                best = window[lo:hi], diff
            if not diff:
                return best
    return best


def _near_match(case: Case, seg: list[str]) -> tuple[float, list[QuoteChange], str, list[str]]:
    """Best window at or above NEAR_MATCH (a lower ratio and no window if none): ratio, real differences, the passage
    closest to the quote, and the window. No differences means the same words, apart from scanning noise."""
    toks, m = case.tokens, len(seg)
    best_ratio, best_i, best_len = 0.0, 0, m
    for length in {max(1, m - 1), m, m + 1}:
        for i, bound in enumerate(_ratio_bounds(toks, seg, length)):
            if bound < NEAR_MATCH or bound <= best_ratio:
                continue
            r = SequenceMatcher(None, toks[i : i + length], seg, autojunk=False).ratio()
            if r > best_ratio:
                best_ratio, best_i, best_len = r, i, length
    window, diff = _differences(toks, best_i, best_len, seg) if best_ratio >= NEAR_MATCH else ([], [])
    seg_set = set(seg)
    evidence, ev_score = "", 0.0
    for p in case.passages:
        pw = set(words(p))
        s = len(pw & seg_set) / (len(pw | seg_set) or 1)
        if s > ev_score:
            evidence, ev_score = p, s
    return best_ratio, diff[:4], evidence, window
