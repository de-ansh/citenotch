import base64
import io
import threading
import urllib.error
import urllib.request
import zipfile

import pytest

from claimcheck import Corpus
from claimcheck.corpus import Case
from claimcheck.web import BadInput, make_server, read_document

PASSWORD = "correct horse battery"


@pytest.fixture(scope="module")
def base():
    case = Case("k", "Mamman Khan versus State of Haryana", ["2025 insc 1113"], "SC", 2025,
                "Separate trial of a legislator without legal reason is unfair to the accused.")
    server = make_server(("127.0.0.1", 0), Corpus([case]), PASSWORD)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def call(url, data=None, password=PASSWORD, **headers):
    if password:
        headers["Authorization"] = "Basic " + base64.b64encode(f"claimcheck:{password}".encode()).decode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers)) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def docx(body, extra=None):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f"<w:document {ns}><w:p><w:r><w:t>{body}</w:t></w:r></w:p></w:document>")
        for name, text in (extra or {}).items():
            z.writestr(name, f"<w:x {ns}><w:p><w:t>{text}</w:t></w:p></w:x>")
    return buf.getvalue()


def test_everything_but_health_needs_the_password(base):
    assert call(base + "/health", password=None)[0] == 200
    for path, data in (("/", None), ("/check", b"x"), ("/nope", None)):
        assert call(base + path, data, password=None)[0] == 401
        assert call(base + path, data, password="wrong password here")[0] == 401
    assert call(base + "/")[0] == 200


def test_will_not_start_without_a_real_password():
    with pytest.raises(ValueError):
        make_server(("127.0.0.1", 0), Corpus([]), "")


def test_check_reports_and_escapes(base):
    code, body = call(base + "/check", b"Separate trial of a legislator without legal reason is unfair to the accused. "
                      b"Mamman Khan v. State of Haryana, 2025 INSC 1113. As in <script>alert(1)</script> (2026) 4 XYZ 9 and Fake <b> (supra).")
    assert code == 200 and "verified: Mamman Khan" in body and "Not checked" in body
    assert "<script" not in body and "<b>" not in body


def test_bad_requests(base):
    assert call(base + "/check", b"  ")[0] == 400
    assert call(base + "/check", b"%PDF-1.7")[0] == 400
    assert call(base + "/check", b"a", **{"Content-Length": "5000001"})[0] == 413  # refused before the body is read
    assert call(base + "/check", b"text", **{"Sec-Fetch-Site": "cross-site"})[0] == 403


def test_docx_includes_footnotes():
    text = read_document(docx("Body.", {"word/footnotes.xml": "Ram v. Shyam, 2025 INSC 1"}))
    assert "Body." in text and "2025 INSC 1" in text


@pytest.mark.parametrize("data", [b"PK\x03\x04junk", docx("x")[:-30], b"\xff\xfe\x00", docx("<!DOCTYPE a>")])
def test_unreadable_files_are_rejected(data):
    with pytest.raises(BadInput):
        read_document(data)
