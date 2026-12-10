"""Data models shared across extraction, verification and reporting."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from enum import Enum


class Status(str, Enum):
    """Outcome of verifying one claim. Ordered by severity in SEVERITY below."""

    VERIFIED = "verified"
    CITATION_EXISTS = "citation_exists"  # right case at that citation, but no claim or quote was checked
    NEEDS_REVIEW = "needs_review"
    PROPOSITION_UNSUPPORTED = "proposition_unsupported"
    QUOTE_MISMATCH = "quote_mismatch"
    CITATION_MISMATCH = "citation_mismatch"
    NOT_FOUND = "not_found"


# Higher number = worse. A claim with several problems reports the worst one.
SEVERITY = {
    Status.VERIFIED: 0,
    Status.CITATION_EXISTS: 1,
    Status.NEEDS_REVIEW: 2,
    Status.PROPOSITION_UNSUPPORTED: 3,
    Status.QUOTE_MISMATCH: 4,
    Status.CITATION_MISMATCH: 5,
    Status.NOT_FOUND: 6,
}


@dataclass
class Citation:
    raw: str  # the citation exactly as written
    case_name: str  # "Hartwell v. Orrin Logistics"; empty when the citation stands without a name
    volume: str  # Indian reporters include the year, e.g. "(1973) 4"
    reporter: str  # as written, e.g. "F. Supp. 2d"
    page: str
    parenthetical: str  # e.g. "9th Cir. 1999"
    start: int  # character offsets in the source text
    end: int

    @property
    def key(self) -> str:
        """Normalised lookup key, e.g. '412 synthrep 118'."""
        return f"{normalise_volume(self.volume)} {normalise_reporter(self.reporter)} {self.page}"


@dataclass
class Claim:
    """A citation plus the text the author attributes to it."""

    citation: Citation
    text: str  # the sentence(s) that make the claim, citation removed
    quotes: list[str] = field(default_factory=list)  # quoted passages attributed to the case
    proposition: str = ""  # claim text with quotes removed


@dataclass
class QuoteChange:
    source: str
    filing: str

    def describe(self) -> str:
        return f"source has '{self.source or '(nothing)'}', filing has '{self.filing or '(nothing)'}'"


@dataclass
class CitationCandidate:
    name: str
    court: str
    year: int
    citation_keys: list[str]


@dataclass
class JudgmentSource:
    name: str
    court: str
    year: int
    citations: list[str]
    decision_date: str = ""
    edition: str = ""
    pdf_url: str = ""
    fictional: bool = False
    # One entry per evidence excerpt, referring to the extracted text, never a court pinpoint.
    evidence_paragraphs: list[int | None] = field(default_factory=list)
    parallel_citation: str = ""


@dataclass
class Finding:
    claim: Claim
    status: Status
    confidence: float  # 0..1, how sure the verifier is of this status
    reason: str
    evidence: list[str] = field(default_factory=list)  # source passages shown to a reviewer

    quote_changes: list[QuoteChange] = field(default_factory=list)
    citation_candidates: list[CitationCandidate] = field(default_factory=list)
    source: JudgmentSource | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        if not self.quote_changes:
            del d["quote_changes"]
        if not self.citation_candidates:
            del d["citation_candidates"]
        if self.source is None:
            del d["source"]
        d["status"] = self.status.value
        return d


@dataclass
class Report:
    doc_sha256: str
    findings: list[Finding]
    corpus_note: str
    unchecked: list[str] = field(default_factory=list)  # references seen in the text that no check covers

    coverage_warnings: list[str] = field(default_factory=list)
    corpus_sha256: str = ""

    @property
    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for f in self.findings:
            out[f.status.value] = out.get(f.status.value, 0) + 1
        return out

    @property
    def worst(self) -> Status:
        if not self.findings:
            return Status.NEEDS_REVIEW  # nothing was checked, so nothing can be called verified
        statuses = [f.status for f in self.findings] + ([Status.NEEDS_REVIEW] if self.unchecked or self.coverage_warnings else [])
        return max(statuses, key=lambda s: SEVERITY[s])

    def to_dict(self) -> dict:
        return {
            "doc_sha256": self.doc_sha256,
            "corpus_note": self.corpus_note,
            **({"corpus_sha256": self.corpus_sha256} if self.corpus_sha256 else {}),
            "counts": self.counts,
            "unchecked": self.unchecked,
            "worst": self.worst.value,
            "findings": [f.to_dict() for f in self.findings],
            **({"coverage_warnings": self.coverage_warnings} if self.coverage_warnings else {}),
        }


def normalise_volume(volume: str) -> str:
    """'(1994) Supp (2)' and '[1994] 2 Supp.' -> '1994 2 supp'."""
    first, *rest = re.findall(r"[a-z0-9]+", volume.lower().replace("suppl", "supp"))
    return " ".join([first, *sorted(rest)])


def normalise_reporter(reporter: str) -> str:
    return "".join(ch for ch in reporter.lower() if ch.isalnum())
