"""A local source-of-truth corpus: case records with full text, indexed by citation and by name."""

from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .extract import find_citations
from .models import normalise_reporter
from .textutil import content_stems, split_sentences, words


@dataclass
class Case:
    id: str
    name: str
    citations: list[str]  # normalised keys like "412 synthrep 118"
    court: str
    year: int
    text: str
    synthetic: bool = False
    _tokens: list[str] = field(default_factory=list, repr=False)
    _passages: list[str] | None = field(default=None, repr=False)

    @property
    def tokens(self) -> list[str]:
        if not self._tokens:
            self._tokens = words(self.text)
        return self._tokens

    @property
    def passages(self) -> list[str]:
        """Overlapping two-sentence windows (plus single sentences) used for evidence retrieval."""
        if self._passages is None:
            sents = [self.text[a:b] for a, b in split_sentences(self.text)]
            out = list(sents)
            out += [f"{sents[i]} {sents[i + 1]}" for i in range(len(sents) - 1)]
            self._passages = out
        return self._passages


def name_tokens(name: str) -> set[str]:
    drop = {"v", "the", "of", "inc", "co", "corp", "llc", "ltd", "et", "al", "vs", "versus", "ors", "anr"}
    return {w for w in words(name) if w not in drop}


def name_similarity(a: str, b: str) -> float:
    ta, tb = name_tokens(a), name_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


class Corpus:
    def __init__(self, cases: list[Case]):
        self.cases = cases
        self._by_key: dict[str, list[Case]] = {}  # reporters do sometimes give two cases one number
        for c in cases:
            for k in c.citations:
                self._by_key.setdefault(k, []).append(c)

    @classmethod
    def from_dir(cls, path: str | Path) -> "Corpus":
        cases = []
        for p in sorted(Path(path).glob("*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            keys = [_cite_key(c) for c in d["citations"]]
            cases.append(
                Case(
                    id=d.get("id", p.stem),
                    name=d["name"],
                    citations=keys,
                    court=d.get("court", ""),
                    year=int(d.get("year", 0)),
                    text=d["text"],
                    synthetic=bool(d.get("synthetic", False)),
                )
            )
        return cls(cases)

    def __len__(self) -> int:
        return len(self.cases)

    def at(self, key: str) -> list[Case]:
        return self._by_key.get(key, [])

    def lookup(self, key: str, name: str = "") -> Case | None:
        """The case at this citation; when several share it, the one whose name fits best."""
        return max(self.at(key), key=lambda c: name_similarity(name, c.name), default=None)

    def find_by_name(self, name: str, threshold: float = 0.6) -> Case | None:
        best, best_s = None, 0.0
        for c in self.cases:
            s = name_similarity(name, c.name)
            if s > best_s:
                best, best_s = c, s
        return best if best_s >= threshold else None

    def find_exact_text(self, tokens: list[str], exclude: Case | None = None) -> Case | None:
        """Which case (other than `exclude`) contains this exact word sequence? Used to spot misattribution."""
        for c in self.cases:
            if c is exclude:
                continue
            if find_subsequence(c.tokens, tokens) >= 0:
                return c
        return None

    def note(self) -> str:
        syn = sum(1 for c in self.cases if c.synthetic)
        base = (
            f"Corpus: {len(self.cases)} cases ({syn} synthetic). 'not_found' means the citation is not in this "
            "corpus; confirm against an authoritative source before concluding it is fabricated."
        )
        return base


def find_subsequence(hay: list[str], needle: list[str]) -> int:
    n, m = len(hay), len(needle)
    if m == 0 or m > n:
        return -1
    first = needle[0]
    for i in range(n - m + 1):
        if hay[i] == first and hay[i : i + m] == needle:
            return i
    return -1


def _cite_key(raw: str) -> str:
    """'412 Synth. Rep. 118' -> '412 synthrep 118'; '[2025] 10 S.C.R. 131' -> '2025 10 scr 131'."""
    cites = find_citations(raw)
    if cites:
        return cites[0].key
    parts = raw.split()
    vol, page = parts[0], parts[-1]
    return f"{vol} {normalise_reporter(' '.join(parts[1:-1]))} {page}"


class BM25:
    """Tiny BM25 over a list of passages. Used to pull the best supporting passages for a proposition."""

    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.docs = docs
        self.k1, self.b = k1, b
        self.toks = [content_stems(d) for d in docs]
        self.avg = (sum(len(t) for t in self.toks) / len(self.toks)) if self.toks else 0.0
        df: Counter[str] = Counter()
        for t in self.toks:
            df.update(set(t))
        n = len(docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}

    def top(self, query: str, k: int = 3) -> list[tuple[float, str]]:
        q = content_stems(query)
        scored = []
        for doc, toks in zip(self.docs, self.toks):
            tf = Counter(toks)
            s = 0.0
            for w in q:
                if w in tf:
                    denom = tf[w] + self.k1 * (1 - self.b + self.b * len(toks) / (self.avg or 1))
                    s += self.idf.get(w, 0.0) * tf[w] * (self.k1 + 1) / denom
            scored.append((s, doc))
        scored.sort(key=lambda x: -x[0])
        return scored[:k]
