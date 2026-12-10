"""A local source-of-truth corpus: case records with full text, indexed by citation and by name."""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import cached_property, lru_cache
from pathlib import Path

from .extract import find_citations
from .models import JudgmentSource, normalise_reporter
from .textutil import content_stems, split_sentences, words


ARCHIVE = "https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com"
OFFICIAL_SEARCH = "https://scr.sci.gov.in/scrsearch/"


@dataclass
class Case:
    id: str
    name: str
    citations: list[str]  # normalised keys like "412 synthrep 118"
    court: str
    year: int
    text: str
    synthetic: bool = False
    aliases: list[str] = field(default_factory=list)  # keys mined from other judgments: may confirm, never accuse
    source: str = ""
    decision_date: str = ""
    published_names: dict[str, str] = field(default_factory=dict)  # reviewed name forms scoped to a citation key
    _tokens: list[str] = field(default_factory=list, repr=False)
    _passages: list[str] | None = field(default=None, repr=False)
    _split: tuple[str, str] | None = field(default=None, repr=False)

    @property
    def tokens(self) -> list[str]:
        if not self._tokens:
            self._tokens = words(self.text)
        return self._tokens

    @property
    def passages(self) -> list[str]:
        """Overlapping two-sentence windows (plus single sentences) used for evidence retrieval."""
        if self._passages is None:
            self._passages = _windows(self.court_text)
        return self._passages

    @property
    def submission_passages(self) -> list[str]:
        return _windows(self.submissions)

    @property
    def court_text(self) -> str:
        """The text without paragraphs that only record what counsel argued."""
        if self._split is None:
            self._split = split_submissions(self.text)
        return self._split[0]

    @property
    def submissions(self) -> str:
        if self._split is None:
            self._split = split_submissions(self.text)
        return self._split[1]

    def matches_published_name(self, key: str, name: str) -> bool:
        label = self.published_names.get(key)
        if not label or not name:
            return False
        def normalized(value: str) -> list[str]:
            return ["v" if word in ("v", "vs", "versus") else word for word in words(value)]
        return normalized(name) == normalized(label)

    def judgment_source(self, passages: list[str], *, matched_key: str = "") -> JudgmentSource:
        """Describe only this resolved record. Arbitrary corpus URLs never become outbound links."""
        parts = self.id.split("_")
        archived = (not self.synthetic and self.source == ARCHIVE and self.court == "Supreme Court of India"
                    and len(parts) == 4 and all(re.fullmatch(r"[0-9]{1,6}", part) for part in parts)
                    and len(parts[0]) == 4 and 1950 <= int(parts[0]) <= 2100)
        # Archive/reporter year and decision year need not agree.
        pdf_url = f"{ARCHIVE}/data/pdf/year={parts[0]}/english/{self.id}_EN.pdf" if archived else ""
        edition = ("Fictional sample" if self.synthetic else
                   "English SCR archive copy (Dattam Labs / eCourts)" if archived else "")
        def display(key: str) -> str:
            if match := re.fullmatch(r"(\d{4}) insc (\d+)", key):
                return f"{match[1]} INSC {match[2]}"
            if match := re.fullmatch(r"(\d{4}) (\d+) scr (\d+)", key):
                return f"[{match[1]}] {match[2]} SCR {match[3]}"
            if match := re.fullmatch(r"(\d{4}) (\d+) scc (\d+)", key):
                return f"({match[1]}) {match[2]} SCC {match[3]}"
            return key

        def normalized(value: str) -> str:
            return " ".join(value.casefold().split())

        locations: list[int | None] = [None] * len(passages)
        if passages:
            paragraphs = [normalized(part) for part in re.split(r"\n[ \t]*\n", self.text.strip()) if part.strip()]
            for index, passage in enumerate(passages):
                if len(words(passage)) < 5:
                    continue
                pattern = re.compile(r"(?<!\w)" + re.escape(normalized(passage)) + r"(?!\w)")
                matches = [ordinal for ordinal, p in enumerate(paragraphs, 1) for _ in pattern.finditer(p)]
                if len(matches) == 1:
                    locations[index] = matches[0]
        return JudgmentSource(
            self.name, self.court, self.year, [display(key) for key in self.citations],
            self.decision_date, edition, pdf_url, self.synthetic, locations,
            display(matched_key) if matched_key in self.aliases and matched_key not in self.citations else "",
        )

    def clear_caches(self) -> None:
        self._tokens, self._passages, self._split = [], None, None


class _StoredCase(Case):
    """A case whose text stays in the database until it is needed."""

    def __init__(self, db: sqlite3.Connection, rowid: int, **fields):
        self._db, self._rowid = db, rowid
        super().__init__(text=None, **fields)

    @property
    def text(self) -> str:
        if self._text is None:
            self._text = self._db.execute("SELECT text FROM cases WHERE rowid = ?", (self._rowid,)).fetchone()[0]
        return self._text

    @text.setter
    def text(self, value: str | None) -> None:
        self._text = value

    def clear_caches(self) -> None:
        super().clear_caches()
        self._text = None


def _windows(text: str) -> list[str]:
    sents = [text[a:b] for a, b in split_sentences(text)]
    return sents + [f"{sents[i]} {sents[i + 1]}" for i in range(len(sents) - 1)]


_SAID = r"(?:submit(?:s|ted)?|contend(?:s|ed)?|argue[sd]?|urge[sd]?|implored|canvassed|pointed out|relie[sd]|placed reliance)"
_WHO = r"(?:counsels?|solicitor general|attorney general|advocate general|advocate|appellants?|respondents?|petitioners?|accused|he|she|they|(?:shri|sri|smt|mr|ms|mrs|dr)\b\.?\s+\w+(?:\s+\w+)?)"
_ARGUMENT = re.compile(
    rf"(?i)\b{_WHO}\b[^.;]{{0,140}}\b{_SAID}\b"
    r"|\bit\s+(?:is|was|has been)\s+(?:\w+\s+){0,3}(?:submitted|contended|argued|urged|canvassed)\b"
    r"|\bassailing\b[^.]{0,120}\bcounsel\b|\bcounsel\b[^.;]{0,100}\bsubmissions?\s+(?:is|was|that)\b"
)
_ARGUMENT_HEADING = re.compile(r"(?i)\b(?:submissions?|contentions?|arguments?)\b(?:\s+(?:made|advanced|on behalf|of|by|for)\b[^.]{0,80})?\s*[:\-–]*\s*$")
_COURT_HEADING = re.compile(r"(?i)\b(?:analysis|discussion|reasoning|reasons|conclusions?|findings?|consideration|our view)\b[^.]{0,40}$")
_COURT_VOICE = re.compile(
    r"(?i)^(?:\d{1,3}\.\s*)?(?:we\b|having\b|heard\b|in our\b|upon consider|on (?:a )?consider|after hearing|this court\b|the (?:question|issue|point)s?\b)"
)


def split_submissions(text: str) -> tuple[str, str]:
    """(the Court's paragraphs, counsel's submissions). Heuristic, and only as good as the paragraph breaks."""
    court, argued = [], []
    in_section = False
    for para in text.split("\n\n"):
        if _COURT_VOICE.match(para):
            in_section = False
            is_argument = False
        else:
            is_argument = in_section or bool(_ARGUMENT.search(para[:260]))
        (argued if is_argument else court).append(para)
        tail = para[-120:]
        if _COURT_HEADING.search(tail):
            in_section = False
        elif _ARGUMENT_HEADING.search(tail) and not tail.rstrip().endswith("."):
            in_section = True
    return "\n\n".join(court), "\n\n".join(argued)


_NAME_NOISE = frozenset(
    "the of and in inc co corp corporation company llc llp ltd limited pvt private ms m s et al etc ors anr others another lr lrs "
    "legal representatives heirs dead died d by through thr mr mrs smt shri sri dr state pradesh".split()
)
_STATES = {"up": "uttar", "mp": "madhya", "hp": "himachal", "ap": "andhra", "wb": "west bengal", "tn": "tamil nadu", "uoi": "union india"}
_INITIALS = re.compile(r"\b(?:[A-Za-z]\.\s?){2,}")
_PARTY_SPLIT = re.compile(r"\s(?:(?i:versus)|v\.|vs\.?|Vs\.?|v)\s")


@lru_cache(maxsize=20_000)
def _parties(name: str) -> tuple[frozenset[str], ...]:
    """Distinctive words of each side: 'M.K. Rao & Ors. v. State of U.P.' -> ({mk, rao}, {uttar})."""
    out = []
    for side in _PARTY_SPLIT.split(name, maxsplit=1):
        side = re.sub(r"(?i)\bM/s\.?\s", "", side)
        side = _INITIALS.sub(lambda m: re.sub(r"[.\s]", "", m[0]) + " ", side)
        side = re.sub(r"\b([A-Z])\s+(?=[A-Z]\b)", r"\1", side)
        toks = [w for w in words(side) if w not in _NAME_NOISE]
        out.append(frozenset(w for t in toks for w in _STATES.get(t, t).split()))
    return tuple(out)


def name_tokens(name: str) -> set[str]:
    return set().union(*_parties(name))


def _same_word(a: str, b: str) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < 5 or a[0] != b[0] or abs(len(a) - len(b)) > 2:
        return False
    return SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.85  # Rajmani / Rajamani


def _overlap(a: frozenset[str], b: frozenset[str]) -> float:
    """Share of the shorter side found in the other; extra words (titles, stray text) do not count against it."""
    small, big = sorted((a, b), key=len)
    return sum(any(_same_word(x, y) for y in big) for x in small) / len(small)


def name_similarity(a: str, b: str) -> float:
    """0 to 1; both parties must match, so the weaker side decides. 0.5 at most when one side cannot be compared."""
    pa, pb = _parties(a), _parties(b)
    if len(pa) != 2 or len(pb) != 2:
        pa, pb = (frozenset().union(*pa),), (frozenset().union(*pb),)
    scores = [_overlap(x, y) for x, y in zip(pa, pb) if x and y]
    if not scores:
        return 0.0
    return min(scores) if len(scores) == len(pa) else min(0.5, *scores)


class Corpus:
    def __init__(self, cases: list[Case]):
        self.cases = cases
        self._db: sqlite3.Connection | None = None
        self.hidden: str | None = None  # id of a case quotations are not searched in; the benchmark hides the judgment it took a quote from
        self._by_key: dict[str, list[Case]] = {}  # reporters do sometimes give two cases one number
        for c in cases:
            for k in [*c.citations, *c.aliases]:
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
                    aliases=list(d.get("aliases", {})),
                    source=d.get("source", ""),
                    decision_date=d.get("decision_date", ""),
                    published_names=d.get("published_names", {}),
                )
            )
        return cls(cases)

    @classmethod
    def open(cls, path: str | Path) -> "Corpus":
        """A directory of case JSON files, or a database made by `write_db`."""
        return cls.from_dir(path) if Path(path).is_dir() else cls.from_db(path)

    @classmethod
    def from_db(cls, path: str | Path) -> "Corpus":
        if not Path(path).is_file():
            raise FileNotFoundError(f"no corpus at {path}")
        # Read-only, and callers check one document at a time, so sharing the connection across threads is safe.
        db = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro&immutable=1", uri=True, check_same_thread=False)
        try:
            columns = {r[1] for r in db.execute("PRAGMA table_info(cases)")}
            source = "source" if "source" in columns else "''"
            date = "decision_date" if "decision_date" in columns else "''"
            names = "published_names" if "published_names" in columns else "'{}'"
            rows = db.execute(
                f"SELECT rowid, id, name, court, year, synthetic, citations, aliases, {source}, {date}, {names} FROM cases ORDER BY rowid"
            ).fetchall()
        except sqlite3.DatabaseError as e:
            db.close()
            raise ValueError(f"{path} is not a claimcheck corpus: {e}") from e
        corpus = cls([
            _StoredCase(db, r[0], id=r[1], name=r[2], court=r[3], year=r[4], synthetic=bool(r[5]),
                        citations=json.loads(r[6]), aliases=json.loads(r[7]), source=r[8], decision_date=r[9], published_names=json.loads(r[10]))
            for r in rows
        ])
        corpus._db = db
        return corpus

    def write_db(self, path: str | Path) -> None:
        """Write a new database next to `path` and move it into place, so a reader never sees half of one."""
        part = Path(f"{path}.part")
        part.unlink(missing_ok=True)
        db = sqlite3.connect(part)
        with db:
            db.execute("CREATE TABLE cases (id TEXT, name TEXT, court TEXT, year INTEGER, synthetic INTEGER, "
                       "citations TEXT, aliases TEXT, text TEXT, source TEXT, decision_date TEXT, published_names TEXT)")
            db.execute("CREATE VIRTUAL TABLE terms USING fts5(text, content='', detail=none, columnsize=0)")
            for n, c in enumerate(self.cases, start=1):
                db.execute("INSERT INTO cases (rowid, id, name, court, year, synthetic, citations, aliases, text, source, decision_date, published_names) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (n, c.id, c.name, c.court, c.year, int(c.synthetic), json.dumps(c.citations), json.dumps(c.aliases), c.text,
                            c.source, c.decision_date, json.dumps(c.published_names)))
                db.execute("INSERT INTO terms (rowid, text) VALUES (?, ?)", (n, " ".join(words(c.text))))
                c.clear_caches()
        db.close()
        part.replace(path)

    def _containing(self, terms: list[str]) -> list[Case]:
        """Cases that contain every term, as far as a cheap test can tell."""
        if self._db is None:
            return [c for c in self.cases if all(t in c.text.lower() for t in terms)]
        if not terms:
            return self.cases
        query = " AND ".join(f'"{t}"' for t in terms)
        rows = self._db.execute("SELECT rowid FROM terms WHERE terms MATCH ? ORDER BY rowid", (query,))
        return [self.cases[r[0] - 1] for r in rows]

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
        # Plain substring tests first: tokenising every case costs seconds and over 1 GB on a real corpus.
        rare = sorted({t for t in tokens if t.isalnum()}, key=len, reverse=True)
        for c in self._containing(rare):
            if c is exclude or c.id == self.hidden:
                continue
            if find_subsequence(c.tokens, tokens) >= 0:
                return c
            c.clear_caches()  # a common phrase can have hundreds of candidates
        return None

    @cached_property
    def snapshot_sha256(self) -> str:
        """Identify the ordered case records in this loaded snapshot, independent of path or storage format."""
        digest = hashlib.sha256(b"citenotch-corpus-records-v1\0")
        # Read SQLite text through the open snapshot, not the filename or the per-case caches.
        texts = (row[0] for row in self._db.execute("SELECT text FROM cases ORDER BY rowid")) if self._db is not None else (
            case.text for case in self.cases
        )
        for case, text in zip(self.cases, texts, strict=True):
            record = (
                case.id, case.name, case.court, case.year, case.synthetic, case.citations, case.aliases,
                case.source, case.decision_date, case.published_names, hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
            digest.update(json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            digest.update(b"\n")
        return digest.hexdigest()

    def note(self) -> str:
        syn = sum(1 for c in self.cases if c.synthetic)
        base = (
            f"Corpus: {len(self.cases)} cases ({syn} synthetic). 'not_found' means the citation is not in this "
            "corpus; confirm against an authoritative source before concluding it is fabricated."
        )
        return base


def find_subsequence(hay: list[str], needle: list[str], *, start: int = 0) -> int:
    n, m = len(hay), len(needle)
    if m == 0 or m > n:
        return -1
    first = needle[0]
    for i in range(start, n - m + 1):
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
