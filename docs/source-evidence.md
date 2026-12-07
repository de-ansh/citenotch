# Source evidence and coverage

CiteNotch separates what it checked in the brief from what it can locate in the judgment. A resolved finding can show the case name, court, decision date (or year), source citations, and edition. This metadata describes the corpus record, not the strength of the claim or the current state of the law.

- **Archived judgment PDF:** Available for English SCR records with provenance from the [Dattam Labs / eCourts open-data archive](https://registry.opendata.aws/indian-supreme-court-judgments/) and a validated archive identifier. The link opens the whole judgment. Unrecognized corpus URLs are never used as links. Fictional records never link to the court.
- **Search official e-SCR:** Older indexes that lack the exact source metadata can point to the [official search page](https://scr.sci.gov.in/scrsearch/) for Indian Supreme Court cases. CiteNotch does not claim that this is a direct case link.
- **Extracted paragraph:** If an excerpt occurs exactly once (ignoring case and whitespace) within a paragraph in the extracted judgment, the app shows that paragraph’s ordinal within the corpus text. It is **not** a court-assigned paragraph or page. Ambiguous, repeated or cross-paragraph matches have no pinpoint. The physical page link for the **uploaded brief** is separate.
- **Coverage:** A missing corpus record, unsupported citation format, unresolved short form and unreadable PDF page are different outcomes. None means a case is fabricated or a claim is legally wrong.

Existing SQLite corpora can still be opened as-is. To add archive links, create a new index from the original ingested JSON, rather than overwriting the one in use:

    python -m claimcheck index data/insc data/insc-with-sources.db

Decision dates are available for records that carry them. Newly ingested JSON preserves a valid decision date from the archive metadata. The archive may use a reporter year different from the decision year.

The app does not fetch judgment PDFs while checking a brief. Links are built from corpus metadata, not from the uploaded text, and open with the referrer disabled. The JSON and review text exports include the resolved source. Review the export before sharing it; it can contain brief excerpts or reviewer notes.
