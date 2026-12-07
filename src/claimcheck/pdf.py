"""Extract PDF text locally and retain the offsets of physical PDF pages."""

from __future__ import annotations

import io
from bisect import bisect_right
from dataclasses import dataclass

MAX_PAGES = 200
MAX_PAGE_STREAM = 2_000_000


class PDFInputError(ValueError):
    """An uploaded PDF could not be checked."""


@dataclass(frozen=True)
class PDFBrief:
    text: str
    page_offsets: tuple[int, ...]
    unreadable_pages: tuple[int, ...]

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
    offsets: list[int] = []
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
                offsets.append(length)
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
    if not offsets or len(unreadable) == len(offsets):
        raise PDFInputError("No text could be extracted from this PDF. Upload an OCR copy or paste the text.")
    return PDFBrief("\n\n".join(parts), tuple(offsets), tuple(unreadable))
