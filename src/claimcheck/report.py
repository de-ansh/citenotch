"""Human-readable rendering of a Report."""

from __future__ import annotations

import textwrap

from .models import Report, Status

_TAG = {
    Status.VERIFIED: "OK    ",
    Status.CITATION_EXISTS: "EXISTS",
    Status.NEEDS_REVIEW: "REVIEW",
    Status.PROPOSITION_UNSUPPORTED: "FLAG  ",
    Status.QUOTE_MISMATCH: "FLAG  ",
    Status.CITATION_MISMATCH: "FLAG  ",
    Status.NOT_FOUND: "FLAG  ",
}


def render_text(report: Report, width: int = 96) -> str:
    lines = [f"claimcheck report  (document sha256 {report.doc_sha256[:16]}...)", ""]
    if report.corpus_sha256:
        lines.insert(1, f"Corpus snapshot SHA-256: {report.corpus_sha256}")
    total = len(report.findings)
    bad = sum(1 for f in report.findings if f.status is not Status.VERIFIED)
    lines.append(f"{total} citation(s) checked: {total - bad} verified, {bad} need attention.")
    lines.append("")
    for f in report.findings:
        lines.append(f"[{_TAG[f.status]}] {f.status.value:<24} {f.claim.citation.raw}")
        lines += textwrap.wrap(f.reason, width=width, initial_indent="    why: ", subsequent_indent="         ")
        if f.source:
            source = f.source
            description = " · ".join(filter(None, (source.name, source.court, source.decision_date or str(source.year or ""), source.edition)))
            lines += textwrap.wrap(description, width=width, initial_indent="    corpus record: ", subsequent_indent="                   ")
            if source.parallel_citation:
                lines.append(f"    matched via parallel citation: {source.parallel_citation}")
            if source.pdf_url:
                lines.append(f"    archived judgment PDF: {source.pdf_url}")
        for ev in f.evidence[:2]:
            lines += textwrap.wrap(ev, width=width, initial_indent="    source: ", subsequent_indent="            ")
        lines.append("")
    if report.unchecked:
        lines.append(f"[REVIEW] {len(report.unchecked)} reference(s) not checked; read these yourself:")
        lines += [f"    {u}" for u in report.unchecked]
        lines.append("")
    lines += textwrap.wrap(report.corpus_note, width=width)
    lines.append("This tool checks consistency with a source corpus. It does not give legal advice and is not a substitute for reading the authority.")
    return "\n".join(lines)
