"""Extract PDF text locally and retain the offsets of physical PDF pages."""

from __future__ import annotations

import io
import re
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass

MAX_PAGES = 200
MAX_PAGE_STREAM = 2_000_000

_SCR_NUMBER = r"\[(?P<year>\d{4})\][ \t]+(?P<volume>\d{1,3})[ \t]+S\.C\.R\."
_SCR_HEADERS = (
    re.compile(_SCR_NUMBER + r"[ \t]+(?P<page>\d{1,5})", re.IGNORECASE),
    re.compile(r"(?P<page>\d{1,5})[ \t]+(?:SUPREME COURT REPORTS[ \t]+)?" + _SCR_NUMBER, re.IGNORECASE),
)


def _without_running_headers(pages: list[str]) -> tuple[list[str], int]:
    """Remove an SCR numbering sequence confirmed on at least three different pages."""
    candidates = []
    for page, text in enumerate(pages):
        for line, content in enumerate(text.split("\n", maxsplit=10)[:10]):
            match = next((m for pattern in _SCR_HEADERS if (m := pattern.fullmatch(content.strip()))), None)
            if match is not None:
                sequence = (match["year"], match["volume"], int(match["page"]) - page)
                candidates.append((page, line, sequence))
                break
    counts = Counter(sequence for _, _, sequence in candidates)
    removed = 0
    for page, line, sequence in candidates:
        if page > 0 and counts[sequence] >= 3:
            lines = pages[page].split("\n")
            del lines[line]
            pages[page] = "\n".join(lines).strip()
            removed += 1
    return pages, removed


class PDFInputError(ValueError):
    """An uploaded PDF could not be checked."""


@dataclass(frozen=True)
class PDFBrief:
    text: str
    page_offsets: tuple[int, ...]
    unreadable_pages: tuple[int, ...]
    skipped_running_headers: int = 0

    def page(self, offset: int) -> int:
        return bisect_right(self.page_offsets, offset)

    def warnings(self) -> list[str]:
        if not self.unreadable_pages:
            return []
        pages = ", ".join(map(str, self.unreadable_pages))
        return [f"No text could be extracted from PDF pages {pages}. Review those pages or use an OCR copy."]


def read_pdf(data: bytes, max_text: int) -> PDFBrief:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise PDFInputError("PDF support is unavailable. Upload a TXT or DOCX copy.") from None

    parts: list[str] = []
    unreadable: list[int] = []
    length = 0
    try:
        with PdfReader(io.BytesIO(data), strict=True) as reader:
            if reader.is_encrypted:
                raise PDFInputError("This PDF is encrypted. Upload an unlocked copy.")
            if len(reader.pages) > MAX_PAGES:
                raise PDFInputError(f"The PDF is too long (limit {MAX_PAGES} pages).")
            for number, page in enumerate(reader.pages, start=1):
                contents = page.get_contents()
                if contents is not None and len(contents.get_data()) > MAX_PAGE_STREAM:
                    raise PDFInputError(f"PDF page {number} is too complex to check. Upload a TXT or DOCX copy.")
                text = page.extract_text().strip()
                if not text:
                    unreadable.append(number)
                parts.append(text)
                length += len(text) + 2
                if length - 2 > max_text:
                    raise PDFInputError(f"The brief is too long (limit {max_text:,} characters).")
    except PDFInputError:
        raise
    except Exception:
        # Parser exceptions may contain fragments of the document.
        raise PDFInputError("This PDF could not be read. Try exporting it again or upload a TXT or DOCX copy.") from None
    if not parts or len(unreadable) == len(parts):
        raise PDFInputError("No text could be extracted from this PDF. Upload an OCR copy or paste the text.")
    parts, skipped = _without_running_headers(parts)
    offsets = []
    length = 0
    for part in parts:
        offsets.append(length)
        length += len(part) + 2
    return PDFBrief("\n\n".join(parts), tuple(offsets), tuple(unreadable), skipped)
