import io
import json

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from claimcheck.pdf import PDFInputError, read_pdf
from test_web import site


def make_pdf(*texts, password=None):
    writer = PdfWriter()
    for text in texts:
        page = writer.add_blank_page(width=600, height=800)
        if not text:
            continue
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        content = DecodedStreamObject()
        text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        lines = ") Tj T* (".join(text.splitlines())
        content.set_data(f"BT /F1 10 Tf 12 TL 24 720 Td ({lines}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = content
    if password:
        writer.encrypt(password)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(("data", "message"), [
    (make_pdf(""), "No text"),
    (make_pdf("hidden", password="secret"), "encrypted"),
    (b"%PDF-1.7 malformed", "could not be read"),
])
def test_invalid_pdf(data, message):
    with pytest.raises(PDFInputError, match=message):
        read_pdf(data, 1000)


def test_pdf_length_guard():
    with pytest.raises(PDFInputError, match="too long"):
        read_pdf(make_pdf("abc", "def"), 7)


def test_pdf_findings_locate_pages_and_flag_incomplete_coverage(site):
    data = make_pdf(
        "Introduction", "",
        "Separate trial of a legislator without legal reason is unfair to the accused. "
        "Mamman Khan v. State of Haryana, 2025 INSC 1113.",
    )
    cookie = site.sign_in("junior@firm.in")
    code, body, _ = site.call("/check", data, cookie=cookie, Accept="application/json")
    assert code == 200
    payload = json.loads(body)
    assert payload["report"]["pdf"] == {"pages": 3, "unreadable_pages": [2]}
    assert payload["report"]["worst"] == "needs_review"
    assert payload["report"]["findings"][0]["status"] == "verified"
    assert payload["report"]["findings"][0]["pdf_pages"] == [3, 3]
    assert 'data-pdf-page="3"' in payload["html"]
    assert "All detected citations passed" not in payload["html"]
    checked = [json.loads(line)["data"] for line in site.log.read_text().splitlines()
               if json.loads(line)["event"] == "document_checked"]
    assert checked[0]["worst"] == "needs_review"


def test_quote_comparison_uses_the_verifiers_word_changes(site):
    brief = (
        b'The court said, "Separate trial of a legislator without legal reason is fair to the accused." '
        b'Mamman Khan v. State of Haryana, 2025 INSC 1113.'
    )
    cookie = site.sign_in("junior@firm.in")
    code, body, _ = site.call("/check", brief, cookie=cookie, Accept="application/json")
    assert code == 200
    payload = json.loads(body)
    finding = payload["report"]["findings"][0]
    assert finding["quote_changes"] == [{"source": "unfair", "filing": "fair"}]
    assert '<del>fair</del>' in payload["html"]
    assert '<ins>unfair</ins>' in payload["html"]


def test_pdf_skips_confirmed_running_headers_and_keeps_citation_pages(site):
    data = make_pdf(
        "[2025] 10 S.C.R. 131 : 2025 INSC 1113\nOpening title",
        "132 SUPREME COURT REPORTS [2025] 10 S.C.R.\n5. The first submission is this.",
        "[2025] 10 S.C.R. 133\nSeparate trial of a legislator without legal reason is unfair to the accused. "
        "Mamman Khan v. State of Haryana, 2025 INSC 1113.",
        "134 [2025] 10 S.C.R.\n7. Closing text.\n[2025] 10 S.C.R. 700",
    )
    cookie = site.sign_in("junior@firm.in")
    code, body, _ = site.call("/check", data, cookie=cookie, Accept="application/json")
    assert code == 200
    report = json.loads(body)["report"]
    assert report["pdf"]["skipped_running_headers"] == 3
    findings = {(f["citation_key"], tuple(f["pdf_pages"])) for f in report["findings"]}
    assert ("2025 10 scr 131", (1, 1)) in findings
    assert ("2025 insc 1113", (3, 3)) in findings
    assert ("2025 10 scr 700", (4, 4)) in findings
    assert all(key not in {"2025 10 scr 133", "2025 10 scr 5", "2025 10 scr 7"} for key, _ in findings)


def test_pdf_keeps_standalone_citations_without_numbering_pattern():
    data = make_pdf("Start", "[2025] 10 S.C.R. 184\nDiscussion", "[2025] 10 S.C.R. 512\nOther discussion")
    result = read_pdf(data, 1000)
    assert result.skipped_running_headers == 0
    assert "[2025] 10 S.C.R. 184" in result.text
    assert "[2025] 10 S.C.R. 512" in result.text
