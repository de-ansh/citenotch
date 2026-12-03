"""Find case citations in text and turn each into a Claim (citation + what is attributed to it).

Scope of this MVP: full case citations of the form
    Party v. Party, 123 Reporter 456 (Court Year)
and Indian citations, with or without a case name:
    2026 INSC 668 · (1973) 4 SCC 225 · 2019 SCC OnLine SC 12 · AIR 1978 SC 597 · [2025] 10 S.C.R. 131
High Court neutral citations (2023:DHC:123), JT, SCALE and short cites ("Id.", "supra", "123 F.3d at 460") are NOT checked;
find_unchecked lists them so they cannot pass silently. Statutes are ignored.
"""

from __future__ import annotations

import re
from itertools import islice

from .models import Citation, Claim
from .textutil import content_stems, normalise_punct, split_sentences

_VS = r"\b(?:v\.?|[vV]s\.?|VS\.?|[vV]/s\.?|(?i:versus))\s+"  # a capital 'V.' alone is usually an initial
_VS_RE = re.compile(_VS)
_CAPITAL_V = re.compile(r"\bV\.?\s+")

_CITE_TAIL = re.compile(
    _VS
    + r"""
    (?P<right>[A-Z0-9][A-Za-z0-9.&'’,\-]*(?:\s+[A-Za-z0-9.&'’,\-]+){0,6}?)
    ,\s+(?P<vol>\d{1,4})\s+
    (?P<rep>[A-Z][A-Za-z0-9.]*(?:\s+[A-Za-z0-9.]+){0,3}?)\s+
    (?P<page>\d{1,5})(?!\w)
    (?:,\s*(?P<pin>\d{1,5})(?:[-–]\d{1,5})?)?
    (?:\s*\((?P<paren>[^()]{0,60})\))?
    """,
    re.X,
)

_INDIAN = re.compile(
    r"""
    (?<!\w)(?:
      (?P<insc>\d{4})(?:\s+|\s?:\s?)INSC(?:\s?:)?
    | \(?(?P<online>\d{4})\)?\s+(?:\(?\d{1,2}\)?\s+)?SCC\s+On\s?[Ll]ine\s+(?P<court>[A-Z][A-Za-z&]*)
    | A\.?\s?I\.?\s?R\.?,?\s+\(?(?P<air>\d{4})\)?\s+(?P<aircourt>S\.?\s?C\.?|(?i:supreme\s+court)|[A-Z][A-Za-z&]*\.?)
    | (?P<vol>(?:\(\d{4}\)|\[\d{4}\]|\d{4})
        (?:\s+(?:\d{1,2}\s+)?(?:Suppl?\.?|\(Suppl?\.?\))(?:\s*(?:\(\d{1,2}\)|\d{1,2}))?|\s*\(?\d{1,2}\)?)?)
      \s*(?P<rep>S\.?\s?C\.?\s?[CR]\.?(?:\s*\((?:Cri|L&S|Civ|Tax)\.?\))?)
    )\s*(?P<page>\d{1,5})(?!\w)
    """,
    re.X,
)
_PARALLEL_SEP = re.compile(r"[\s,:=/|]*")
_BEFORE_INDIAN = re.compile(r"[\s,:(\[\-–]*(?:reported\s+(?:in|as|at))?[\s,:(\[\-–]*$")

# Words that introduce a citation but are not part of the case name.
_SIGNALS = frozenset(
    "see also accord cf compare contra but under per citing quoting in as and e.g. see,".split()
)
_CONNECTORS = frozenset({"of", "the", "and", "for", "ex", "rel.", "de", "la", "&", "in"})
_RIGHT_CONNECTORS = _CONNECTORS | {"by", "through", "&"}
_MAX_LEFT_TOKENS = 6

_QUOTE_RE = re.compile(r'"([^"]{12,}?)"')


def _left_party(text: str, v_start: int) -> tuple[str, int] | None:
    floor = max(0, v_start - 400)  # ample for _MAX_LEFT_TOKENS; the whole prefix would be quadratic in long texts
    toks = [(m.group(0), m.start() + floor) for m in re.finditer(r"\S+", text[floor:v_start])]
    taken: list[tuple[str, int]] = []
    for tok, pos in reversed(toks[-_MAX_LEFT_TOKENS:]):
        bare = tok.lstrip("(\"“[").rstrip(",")
        if not bare:
            break
        if bare[0].isupper() or bare[0].isdigit() or bare[0] == "&" or bare.lower() in _CONNECTORS:
            taken.append((bare, pos + len(tok) - len(tok.lstrip("(\"“["))))
            # sentence-ending punctuation on the token *before* this one will stop the walk next round
            continue
        break
    taken.reverse()
    # Drop leading signal words ("See", "Under", "In", ...) and dangling connectors.
    while taken and (taken[0][0].lower().strip(".,") in _SIGNALS or taken[0][0].lower() in _CONNECTORS):
        taken.pop(0)
    # "This Court in X", "49. X", "See X": the name starts after the lead-in.
    for i in range(len(taken) - 1, -1, -1):
        if taken[i][0].lower() in {"in", "see"} or re.fullmatch(r"[\d.]+[.;\]]", taken[i][0]):
            taken = taken[i + 1 :]
            break
    if not taken:
        return None
    # A token ending a previous sentence (e.g. "held.") is lowercase and already stopped the walk; an
    # all-caps/capitalised token ending in '.' that is not an abbreviation also starts a new sentence.
    for i in range(len(taken) - 1, 0, -1):
        prev = taken[i - 1][0]
        if prev.endswith((".", "!", "?", ";", ":")) and prev.lower().rstrip(".") not in {
            "inc", "co", "corp", "ltd", "llc", "bros", "assn", "dep't", "ct", "no", "st", "u.s", "mr", "mrs", "dr"
        } and len(prev.rstrip(".")) > 3:
            taken = taken[i:]
            break
    name = " ".join(t for t, _ in taken)
    return name, taken[0][1]


def _indian_name(text: str, floor: int, core_start: int) -> tuple[str, int] | None:
    """Case name written directly before an Indian citation, searching no further back than `floor`."""
    end = floor + len(_BEFORE_INDIAN.sub("", text[floor:core_start]))
    vs = list(_VS_RE.finditer(text, floor, end)) or list(_CAPITAL_V.finditer(text, floor, end))
    if not vs:
        return None
    right = text[vs[-1].end() : end]
    toks = right.split()
    if not 1 <= len(toks) <= 12 or ";" in right:
        return None
    for t in toks:
        bare = t.lstrip("(\"“[")
        if not (bare[:1].isupper() or bare[:1].isdigit() or bare.lower().strip(",.") in _RIGHT_CONNECTORS):
            return None
    left = _left_party(text, vs[-1].start())
    if left is None or left[1] < floor:
        return None
    return f"{left[0].rstrip(',')} v. {' '.join(toks)}", left[1]


def _find_indian(text: str) -> list[Citation]:
    out: list[Citation] = []
    floor, prev_name = 0, ""
    for m in _INDIAN.finditer(text):
        start, name = m.start(), ""
        if out and _PARALLEL_SEP.fullmatch(text, floor, m.start()):
            name = prev_name
        else:
            found = _indian_name(text, floor, m.start())
            if found:
                name, start = found
        if m["insc"]:
            vol, rep = m["insc"], "INSC"
        elif m["online"]:
            vol, rep = m["online"], f"SCC OnLine {m['court']}"
        elif m["air"]:
            court = re.sub(r"[.\s]", "", m["aircourt"])
            vol, rep = m["air"], "AIR " + ("SC" if court.lower() == "supremecourt" else court)
        else:
            vol, rep = m["vol"], re.sub(r"\s+", " ", m["rep"])
        out.append(Citation(text[start : m.end()], name, vol, rep, m["page"], "", start, m.end()))
        floor, prev_name = m.end(), name
    return out


def find_citations(text: str) -> list[Citation]:
    out = _find_indian(text)
    indian = [(c.start, c.end) for c in out]
    for m in _CITE_TAIL.finditer(text):
        if any(m.start() < b and a < m.end() for a, b in indian):
            continue
        left = _left_party(text, m.start())
        if left is None:
            continue
        left_name, start = left
        right = re.sub(r"\s+", " ", m.group("right")).strip().rstrip(",")
        end = m.end()
        out.append(
            Citation(
                raw=text[start:end],
                case_name=f"{left_name.rstrip(',')} v. {right}",
                volume=m.group("vol"),
                reporter=re.sub(r"\s+", " ", m.group("rep")).strip(),
                page=m.group("page"),
                parenthetical=(m.group("paren") or "").strip(),
                start=start,
                end=end,
            )
        )
    out.sort(key=lambda c: c.start)
    return sorted(out + _find_supra(text, out), key=lambda c: c.start)


_SUPRA = re.compile(r"(?P<name>[A-Z][\w.&'’-]*(?:,?\s+(?:of|and|the|v\.?|vs\.?|versus|&|[A-Z(][\w.&'’)-]*)){0,11}),?\s*[\[(]?(?i:supra)\b[\])]?")
_MAX_SUPRA = 300  # shortcut: matching is quadratic; any beyond this stay unchecked, raise it if real briefs get there
_REPORTER_ORDER = ("INSC", "SCR")  # what the open corpus is keyed by; any other parallel citation is a fallback


def _find_supra(text: str, full: list[Citation]) -> list[Citation]:
    """'Mamman Khan (supra)' as a repeat of the one earlier full citation it can mean; ambiguous ones are left alone."""
    from .corpus import _parties, name_similarity  # corpus imports this module

    out: list[Citation] = []
    for m in islice(_SUPRA.finditer(text), _MAX_SUPRA):
        name, start = m["name"], m.start()
        lead = list(re.finditer(r"\b(?:[Ii]n|[Ss]ee|[Uu]nder|[Pp]er|[Vv]ide|[Tt]hus|[Aa]s)\s+", name))
        if lead:
            name, start = name[lead[-1].end() :], start + lead[-1].end()
        sides = _parties(name)
        short = sides[0]
        if not short:
            continue
        hits = []
        for c in full:
            if c.end > start or not c.case_name:
                continue
            if len(sides) == 2:
                same = name_similarity(name, c.case_name) >= 0.6
            else:
                same = any(short <= side for side in _parties(c.case_name))
            if same:
                hits.append(c)
        if not hits or any(name_similarity(h.case_name, hits[0].case_name) < 0.9 for h in hits):
            continue
        if len({(h.reporter, h.key) for h in hits}) != len({h.reporter for h in hits}):
            continue  # the same parties at two places in one reporter: cannot tell which is meant
        order = {r: i for i, r in enumerate(_REPORTER_ORDER)}
        best = min(hits, key=lambda h: order.get(h.reporter.replace(".", "").replace(" ", ""), len(order)))
        out.append(Citation(text[start : m.end()], best.case_name, best.volume, best.reporter, best.page, best.parenthetical, start, m.end()))
    return out


_OTHER_REPORTERS = r"(?:SCALE|Scale|Cri\.?\s?L\.?\s?J\.?|CrLJ|Mh\.?\s?L\.?\s?J\.?|JT|DLT|KLT|MLJ|ITR|RCR|Comp\.?\s?Cas\.?)"
_UNCHECKED = re.compile(
    rf"""
      \b\d{{4}}\s?:\s?[A-Z][A-Za-z-]{{1,12}}\s?:\s?\d+(?:-[A-Z]+)?                               # 2023:DHC:123-DB
    | \b\d{{1,4}}\s+[A-Z][\w.]*(?:\s+[\w.]+){{0,3}}?\s+at\s+\d{{1,5}}\b                                    # 123 F.3d at 460
    | \bMANU/\w+/\d+/\d+
    | \bJT\s*\(?\d{{4}}\)?\s*\(?\d{{1,2}}\)?\s*SC\s*\d+
    | [(\[]\d{{4}}[)\]]\s*\d{{0,3}}\s*[A-Z][A-Za-z.&]*(?:\s+[A-Z][A-Za-z.&]*){{0,3}}\s+\d+       # (1992) 1 UPLBEC 30
    | \b\d{{4}}\s*\(?\d{{0,3}}\)?\s*{_OTHER_REPORTERS}\s+(?:SC\s+)?\d+                          # 2008 (6) SCALE 415
    | \b\d{{1,3}}\s*\(\d{{4}}\)\s*{_OTHER_REPORTERS}\s+\d+                                      # 99 (2002) DLT 1
    | \b(?:[A-Z][\w.&'-]*\s+){{0,4}}\(?(?i:supra)\b\)?
    | (?<!\w)(?:Id\.|(?i:ibid)\b\.?)(?:\s+at\s+\d+)?
    """,
    re.X,
)
_NAME_ONLY = re.compile(rf"(?=\S){_VS}(?P<right>[A-Z][\w.&'’-]*(?:\s+(?:of|and|the|[A-Z&][\w.&'’-]*)){{0,6}})")


def _is_title_line(text: str, pos: int) -> bool:
    """The document's own cause title: a short line of its own that does not end a sentence."""
    a, b = text.rfind("\n", 0, pos) + 1, text.find("\n", pos)
    line = text[a : b if b >= 0 else len(text)].strip()
    return len(line.split()) <= 16 and not line.endswith((".", ",", ";", ":"))


def find_unchecked(text: str) -> list[str]:
    """References that look like authority but that find_citations does not read, each listed once."""
    from .corpus import name_similarity  # corpus imports this module

    cites = find_citations(text)
    spans = [(c.start, c.end) for c in cites]
    names = [c.case_name for c in cites if c.case_name]
    found: list[tuple[int, str]] = []

    def free(a: int, b: int) -> bool:
        return not any(s < b and a < e for s, e in spans)

    for m in _UNCHECKED.finditer(text):
        if free(*m.span()):
            found.append((m.start(), m[0]))
    for m in _NAME_ONLY.finditer(text):
        left = _left_party(text, m.start())
        if left is None or not free(left[1], m.end()) or _is_title_line(text, m.start()):
            continue
        name = f"{left[0]} v. {m['right']}"
        if not any(name_similarity(name, n) >= 0.6 for n in names):
            found.append((left[1], text[left[1] : m.end()]))
    return list(dict.fromkeys(" ".join(t.split()) for _, t in sorted(found)))


def _mask(text: str, cites: list[Citation], fill: str = "X") -> str:
    chars = list(text)
    for c in cites:
        for i in range(c.start, c.end):
            chars[i] = fill if not chars[i].isspace() else chars[i]
    return "".join(chars)


def extract_quotes(s: str) -> list[str]:
    s = normalise_punct(s)
    return [q.strip() for q in _QUOTE_RE.findall(s)]


def _quoted_spans(text: str) -> list[tuple[int, int]]:
    """Where quotations lie. Straight quotes are paired only in paragraphs where they balance."""
    spans = [m.span() for m in re.finditer(r"“[^“”]{12,}”", text)]
    for para in re.finditer(r"\S[\s\S]*?(?=\n[ \t]*\n|\Z)", text):
        marks = [para.start() + m.start() for m in re.finditer('"', para[0])]
        if len(marks) % 2 == 0:
            spans += [(a, b + 1) for a, b in zip(marks[::2], marks[1::2])]
    return spans


def _whole_quotes(spans: list[tuple[int, int]], text: str) -> list[tuple[int, int]]:
    """Join sentences that are cut apart inside a quotation; a quotation in pieces would not be checked."""
    quoted = _quoted_spans(text)
    out: list[tuple[int, int]] = []
    for a, b in spans:
        if out and any(qa < out[-1][1] < qb and qa < a < qb for qa, qb in quoted):
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def extract_claims(text: str) -> list[Claim]:
    cites = find_citations(text)
    if not cites:
        return []
    spans = _whole_quotes(split_sentences(_mask(text, cites)), text)
    uncited = _mask(text, cites, " ")  # other citations in the sentence are not part of the claim
    claims: list[Claim] = []
    for c in cites:
        idx = next((i for i, (a, b) in enumerate(spans) if a <= c.start < b), None)
        if idx is None:
            continue
        a, b = spans[idx]
        own = uncited[a:b].strip()
        claim_text = own
        # A bare citation sentence ("See Smith v. Jones, ...") carries no claim of its own: the claim
        # is the sentence before it.
        if len(content_stems(own)) < 3 and idx > 0:
            pa, pb = spans[idx - 1]
            claim_text = (uncited[pa:pb] + " " + own).strip()
        quotes = extract_quotes(claim_text)
        proposition = _QUOTE_RE.sub(" ", normalise_punct(claim_text))
        proposition = re.sub(r"\s+", " ", proposition).strip()
        claims.append(Claim(citation=c, text=claim_text, quotes=quotes, proposition=proposition))
    return claims
