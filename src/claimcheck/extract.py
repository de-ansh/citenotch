"""Find case citations in text and turn each into a Claim (citation + what is attributed to it).

Scope of this MVP: full case citations of the form
    Party v. Party, 123 Reporter 456 (Court Year)
Short cites ("Id.", "Smith, 123 F.3d at 460") and statutes are NOT handled yet; the report says so.
"""

from __future__ import annotations

import re

from .models import Citation, Claim
from .textutil import content_stems, normalise_punct, split_sentences

_CITE_TAIL = re.compile(
    r"""
    \bv\.\s+
    (?P<right>[A-Z0-9][A-Za-z0-9.&'’,\-]*(?:\s+[A-Za-z0-9.&'’,\-]+){0,6}?)
    ,\s+(?P<vol>\d{1,4})\s+
    (?P<rep>[A-Z][A-Za-z0-9.]*(?:\s+[A-Za-z0-9.]+){0,3}?)\s+
    (?P<page>\d{1,5})(?!\w)
    (?:,\s*(?P<pin>\d{1,5})(?:[-–]\d{1,5})?)?
    (?:\s*\((?P<paren>[^()]{0,60})\))?
    """,
    re.X,
)

# Words that introduce a citation but are not part of the case name.
_SIGNALS = frozenset(
    "see also accord cf compare contra but under per citing quoting in as and e.g. see,".split()
)
_CONNECTORS = frozenset({"of", "the", "and", "for", "ex", "rel.", "de", "la", "&", "in"})
_MAX_LEFT_TOKENS = 6

_QUOTE_RE = re.compile(r'"([^"]{12,}?)"')


def _left_party(text: str, v_start: int) -> tuple[str, int] | None:
    prefix = text[:v_start]
    toks = [(m.group(0), m.start()) for m in re.finditer(r"\S+", prefix)]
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


def find_citations(text: str) -> list[Citation]:
    out: list[Citation] = []
    for m in _CITE_TAIL.finditer(text):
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
    return out


def _mask(text: str, cites: list[Citation]) -> str:
    chars = list(text)
    for c in cites:
        for i in range(c.start, c.end):
            chars[i] = "X" if not chars[i].isspace() else chars[i]
    return "".join(chars)


def extract_quotes(s: str) -> list[str]:
    s = normalise_punct(s)
    return [q.strip() for q in _QUOTE_RE.findall(s)]


def extract_claims(text: str) -> list[Claim]:
    cites = find_citations(text)
    if not cites:
        return []
    spans = split_sentences(_mask(text, cites))
    claims: list[Claim] = []
    for c in cites:
        idx = next((i for i, (a, b) in enumerate(spans) if a <= c.start < b), None)
        if idx is None:
            continue
        a, b = spans[idx]
        own = (text[a : c.start] + " " + text[c.end : b]).strip()
        claim_text = own
        # A bare citation sentence ("See Smith v. Jones, ...") carries no claim of its own: the claim
        # is the sentence before it.
        if len(content_stems(own)) < 3 and idx > 0:
            pa, pb = spans[idx - 1]
            claim_text = (text[pa:pb] + " " + own).strip()
        quotes = extract_quotes(claim_text)
        proposition = _QUOTE_RE.sub(" ", normalise_punct(claim_text))
        proposition = re.sub(r"\s+", " ", proposition).strip()
        claims.append(Claim(citation=c, text=claim_text, quotes=quotes, proposition=proposition))
    return claims
