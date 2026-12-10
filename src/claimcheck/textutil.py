"""Text normalisation helpers: tokenising, crude stemming, sentence splitting."""

from __future__ import annotations

import re

_PUNCT_MAP = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "“": '"',
        "”": '"',
        "–": "-",
        "—": "-",
        " ": " ",
        "…": "...",
    }
)

_WORD_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")

STOPWORDS = frozenset(
    """a an and are as at be been being by can could did do does for from had has have he her his if in into is it its
    may might more most of on or our shall she should so such than that the their them then there these they this those
    to was were what when where which who whom will with would you your also any each other some""".split()
)

# Words that flip the polarity of a proposition. "without" is deliberately excluded: it is common in
# neutral legal phrasing ("without a reasonable basis") and would cause false alarms.
NEGATIONS = frozenset("not no never none neither nor cannot".split())


def normalise_punct(s: str) -> str:
    return s.translate(_PUNCT_MAP)


def words(s: str) -> list[str]:
    """Lowercased word tokens with punctuation and brackets dropped ('[t]he' -> 'the')."""
    return _WORD_RE.findall(normalise_punct(s).lower())


def word_excerpt(text: str, start: int, expected: list[str]) -> str:
    """Slice original text at word offsets, preserving source spelling and punctuation."""
    # An ellipsis is a delimiter either way. Avoid expanding it into three characters here.
    normalized = normalise_punct(text.replace("…", " ")).lower()
    if len(normalized) != len(text):
        return ""  # Unicode case expansion can make original character offsets unreliable.
    first, end = None, 0
    for index, match in enumerate(_WORD_RE.finditer(normalized)):
        if index < start:
            continue
        if match[0] != expected[index - start]:
            return ""
        if first is None:
            first = match.start()
        if index == start + len(expected) - 1:
            end = match.end()
            break
    return text[first:end] if first is not None and end else ""


def stem(w: str) -> str:
    if w.endswith("'s"):
        w = w[:-2]
    if len(w) > 5 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 5 and w.endswith("ing"):
        return w[:-3]
    if len(w) > 4 and w.endswith("ed"):
        return w[:-2]
    if len(w) > 4 and w.endswith("es"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def content_stems(s: str) -> list[str]:
    return [stem(w) for w in words(s) if w not in STOPWORDS and len(w) > 1]


def has_negation(s: str) -> bool:
    for w in words(s):
        if w in NEGATIONS or w.endswith("n't"):
            return True
    return False


_ABBREV = frozenset({"mr", "mrs", "ms", "dr", "no", "cir", "id", "inc", "co", "corp", "st", "vs", "v", "ct"})
_BOUNDARY = re.compile(r"""[.!?]["”')\]]*\s+(?=["“(\[]?[A-Z])""")


def split_sentences(text: str) -> list[tuple[int, int]]:
    """Return (start, end) spans of sentences. Mask citations first so their periods do not split.

    Blank lines are hard boundaries, so headings and titles without a final period never merge into the
    following sentence.
    """
    out: list[tuple[int, int]] = []
    for para in re.finditer(r"\S[\s\S]*?(?=\n[ \t]*\n|\Z)", text):
        base = para.start()
        out += [(a + base, b + base) for a, b in _split_paragraph(para.group(0))]
    return out


def _split_paragraph(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start = 0
    for m in _BOUNDARY.finditer(text):
        before = re.findall(r"[A-Za-z]+", text[max(0, m.start() - 12) : m.start() + 1])
        if before and before[-1].lower() in _ABBREV and text[m.start()] == ".":
            continue
        closers = len(m.group(0)[1:].rstrip())  # closing quotes/brackets stay with the sentence
        spans.append((start, m.start() + 1 + closers))
        start = m.end()
    if start < len(text):
        spans.append((start, len(text)))
    # Trim whitespace at span edges
    out = []
    for a, b in spans:
        seg = text[a:b]
        a += len(seg) - len(seg.lstrip())
        b -= len(seg) - len(seg.rstrip())
        if b > a:
            out.append((a, b))
    return out
