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
from .extract import extract_claims, find_unchecked
from .models import SEVERITY, Claim, Finding, Report, Status, normalise_reporter
from .textutil import content_stems, has_negation, words

NEAR_MATCH = 0.8  # word similarity above which a quote counts as altered rather than invented
NAME_MATCH = 0.6  # below this the case name is doubtful; below 0.5 it is a different case
MIN_STEMS_WITH_QUOTE = 5  # content words of non-quoted text needed before it is judged as a proposition
_ELLIPSIS = re.compile(r"\s*(?:\[\s*\.\.\.\s*\]|\.\.\.|…)\s*")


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
        return Judgement(Status.VERIFIED, best_cov, f"supported by a passage in the cited case ({best_cov:.0%})", ev)


class Verifier:
    def __init__(self, corpus: Corpus, judge: PropositionJudge | None = None, audit: AuditLog | None = None):
        self.corpus = corpus
        self.judge = judge or LexicalJudge()
        self.audit = audit

    # -- public API ---------------------------------------------------------------------------------
    def check_text(self, text: str) -> Report:
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        claims = extract_claims(text)
        findings = [self.check_claim(c) for c in claims]
        note = self.corpus.note()
        unchecked = find_unchecked(text)
        if not claims:
            note += " No supported citations were found in the text, so nothing was verified."
        report = Report(doc_sha256=digest, findings=findings, corpus_note=note, unchecked=unchecked)
        if self.audit:
            self.audit.append(
                "document_checked",
                {"doc_sha256": digest, "claims": len(claims), "unchecked": unchecked, "worst": report.worst.value},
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
                    )
                return Finding(
                    claim,
                    Status.CITATION_MISMATCH,
                    0.85,
                    f"a case named '{named.name}' exists in the corpus, but not at '{c.volume} {c.reporter} {c.page}'",
                    [named.name],
                )
            return Finding(
                claim,
                Status.NOT_FOUND,
                0.7,
                f"'{c.volume} {c.reporter} {c.page}' is not in the corpus and no case with this name was found",
            )
        if not c.case_name and len(self.corpus.at(c.key)) > 1:
            names = [x.name for x in self.corpus.at(c.key)]
            return Finding(claim, Status.NEEDS_REVIEW, 0.5, "several cases share this citation and no case name was given", names)
        similarity = name_similarity(c.case_name, case.name) if c.case_name else 1.0
        if similarity < 0.5:
            return Finding(
                claim,
                Status.CITATION_MISMATCH,
                0.9,
                f"'{c.volume} {c.reporter} {c.page}' resolves to '{case.name}', not '{c.case_name}'",
                [case.name],
            )

        findings: list[Finding] = []
        if similarity < NAME_MATCH:
            why = f"'{c.volume} {c.reporter} {c.page}' resolves to '{case.name}', which only partly matches '{c.case_name}'"
            findings.append(Finding(claim, Status.NEEDS_REVIEW, 0.5, why, [case.name]))
        for q in claim.quotes:
            f = self._check_quote(claim, q, case)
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
            return Finding(claim, Status.VERIFIED, j.confidence, j.reason, j.evidence)
        if not c.case_name and not claim.quotes:
            return Finding(
                claim, Status.NEEDS_REVIEW, 0.5, f"resolves to '{case.name}', but no case name or claim was given to check"
            )
        if not any(len(words(seg)) >= 3 for q in claim.quotes for seg in _ELLIPSIS.split(q)):
            return Finding(claim, Status.CITATION_EXISTS, 0.6, "the citation is the named case, but no claim or quote was checked")
        return Finding(claim, Status.VERIFIED, 0.9, "quote matches the cited case word for word")

    # -- quotes -------------------------------------------------------------------------------------
    def _check_quote(self, claim: Claim, quote: str, case: Case) -> Finding | None:
        segments = [words(s) for s in _ELLIPSIS.split(quote)]
        segments = [s for s in segments if len(s) >= 3]
        if not segments:
            return None
        argued_only = False
        for seg in segments:
            if find_subsequence(case.tokens, seg) >= 0:
                argued_only = argued_only or (
                    bool(case.submissions)
                    and find_subsequence(words(case.court_text), seg) < 0
                    and find_subsequence(words(case.submissions), seg) >= 0
                )
                continue
            other = self.corpus.find_exact_text(seg, exclude=case)
            if other is not None:
                return Finding(
                    claim,
                    Status.QUOTE_MISMATCH,
                    0.9,
                    f"quoted text appears in '{other.name}', not in the cited case",
                    [other.name],
                )
            ratio, diff, evidence = _near_match(case, seg)
            if ratio >= NEAR_MATCH and diff:
                return Finding(
                    claim,
                    Status.QUOTE_MISMATCH,
                    min(0.95, ratio),
                    "near match to the cited case with altered wording: " + "; ".join(diff),
                    [evidence],
                )
            return Finding(claim, Status.QUOTE_MISMATCH, 0.85, "quoted text not found in the cited case", [evidence] if evidence else [])
        if argued_only:
            why = "quoted words appear only where the judgment records counsel's submissions, not in the Court's own reasoning"
            return Finding(claim, Status.NEEDS_REVIEW, 0.6, why)
        return None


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


def _near_match(case: Case, seg: list[str]) -> tuple[float, list[str], str]:
    """Best window at or above NEAR_MATCH (a lower ratio and no diff if none), and the passage closest to the quote."""
    toks, m = case.tokens, len(seg)
    best_ratio, best_i, best_len = 0.0, 0, m
    for length in {max(1, m - 1), m, m + 1}:
        for i, bound in enumerate(_ratio_bounds(toks, seg, length)):
            if bound < NEAR_MATCH or bound <= best_ratio:
                continue
            r = SequenceMatcher(None, toks[i : i + length], seg, autojunk=False).ratio()
            if r > best_ratio:
                best_ratio, best_i, best_len = r, i, length
    window = toks[best_i : best_i + best_len] if best_ratio >= NEAR_MATCH else []
    diff = []
    for tag, a0, a1, b0, b1 in SequenceMatcher(None, window, seg, autojunk=False).get_opcodes() if window else []:
        if tag == "equal":
            continue
        src, got = " ".join(window[a0:a1]) or "(nothing)", " ".join(seg[b0:b1]) or "(nothing)"
        diff.append(f"source has '{src}', filing has '{got}'")
    seg_set = set(seg)
    evidence, ev_score = "", 0.0
    for p in case.passages:
        pw = set(words(p))
        s = len(pw & seg_set) / (len(pw | seg_set) or 1)
        if s > ev_score:
            evidence, ev_score = p, s
    return best_ratio, diff[:4], evidence
