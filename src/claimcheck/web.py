"""Small password-protected web page for checking one brief at a time. Standard library only; run it behind TLS.

    CLAIMCHECK_PASSWORD=... python -m claimcheck.web --corpus data/insc --audit audit/web.jsonl

Briefs are held in memory for one request and never written to disk.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import io
import os
import sys
import threading
import zipfile
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.etree import ElementTree

from .audit import AuditLog
from .corpus import Corpus
from .models import Report, Status
from .verify import Verifier

MAX_UPLOAD = 5_000_000
MAX_TEXT = 400_000  # characters, roughly a 130-page brief
MIN_PASSWORD = 16
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

SCRIPT = """
const form = document.forms[0], out = document.getElementById('out'), button = form.querySelector('button');
form.addEventListener('submit', async e => {
  e.preventDefault();
  const file = form.file.files[0];
  if (file && file.size > 5e6) { out.textContent = 'The file is too large (limit 5 MB).'; return; }
  button.disabled = true; out.textContent = 'Checking\\u2026';
  try {
    const r = await fetch('/check', {method: 'POST', body: file || form.text.value,
      headers: {'Content-Type': 'application/octet-stream'}});
    const body = await r.text();
    if (r.ok) out.innerHTML = body; else out.textContent = body;
  } catch (err) { out.textContent = 'Could not reach the server. Please try again.'; }
  button.disabled = false;
});
"""
STYLE = """
body{font:16px/1.5 system-ui,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1rem;color:#1b1b1b;background:#fff}
textarea{width:100%;box-sizing:border-box;min-height:12rem;font:inherit}label{display:block;margin:.8rem 0 .2rem;font-weight:600}
button{margin:1rem 0;padding:.5rem 1.2rem;font:inherit}article{border-left:5px solid;padding:.1rem 1rem;margin:1rem 0}
.ok{border-color:#1a7f37}.review{border-color:#9a6700}.flag{border-color:#b3261e}blockquote{margin:.4rem 0;color:#444}
@media(prefers-color-scheme:dark){body{background:#161616;color:#eee}blockquote{color:#bbb}}
"""
_CSP = "default-src 'none'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'; " + "; ".join(
    f"{kind}-src 'sha256-{base64.b64encode(hashlib.sha256(code.encode()).digest()).decode()}'"
    for kind, code in (("script", SCRIPT), ("style", STYLE))
)
PAGE = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>claimcheck</title><style>{STYLE}</style></head><body><h1>claimcheck</h1>
<p>Checks the cases a brief cites against %d judgments. It is an aid, not legal advice: read the authority yourself.</p>
<form><label for="text">Paste the brief</label><textarea id="text" name="text"></textarea>
<label for="file">or choose a .txt or .docx file</label><input type="file" id="file" name="file" accept=".txt,.docx">
<div><button>Check</button></div></form><main id="out" aria-live="polite"></main><script>{SCRIPT}</script></body></html>"""


class BadInput(ValueError):
    """A problem with the upload that the user can fix."""


def read_document(data: bytes) -> str:
    if data[:4] == b"PK\x03\x04":
        text = _docx_text(data)
    elif data[:5] == b"%PDF-":
        raise BadInput("PDF is not supported yet. Please save the brief as .docx or .txt.")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise BadInput("This file is not UTF-8 text or .docx.") from None
    if not text.strip():
        raise BadInput("There is no text to check.")
    if len(text) > MAX_TEXT:
        raise BadInput(f"The brief is too long (limit {MAX_TEXT:,} characters).")
    return text


def _docx_text(data: bytes) -> str:
    """Body, then footnotes and endnotes, where briefs often put their citations."""
    out: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
            if "word/document.xml" not in names:
                raise BadInput("This is not a .docx file.")
            for part in ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml"):
                if part not in names:
                    continue
                with z.open(part) as fh:
                    xml = fh.read(20_000_001)  # read, not the declared size: a zip bomb can lie about it
                if len(xml) > 20_000_000 or b"<!DOCTYPE" in xml:
                    raise BadInput("This .docx file cannot be read safely.")
                for p in ElementTree.fromstring(xml).iter(f"{_W}p"):
                    bits = {f"{_W}t": None, f"{_W}tab": " ", f"{_W}br": "\n"}
                    out.append("".join((e.text or "") if bits[e.tag] is None else bits[e.tag] for e in p.iter() if e.tag in bits))
    except (zipfile.BadZipFile, ElementTree.ParseError, RuntimeError, NotImplementedError, EOFError, OSError) as e:
        raise BadInput("This .docx file is damaged or encrypted.") from e
    return "\n\n".join(out)


def render_html(report: Report) -> str:
    css = {Status.VERIFIED: "ok", Status.CITATION_EXISTS: "review", Status.NEEDS_REVIEW: "review"}
    bad = sum(f.status is not Status.VERIFIED for f in report.findings)
    out = [f"<h2>{len(report.findings)} citations checked, {bad} need attention</h2>"]
    for f in report.findings:
        out.append(f'<article class="{css.get(f.status, "flag")}"><h3>{escape(f.status.value.replace("_", " "))}: ')
        out.append(f"{escape(f.claim.citation.raw)}</h3><p>{escape(f.reason)}</p>")
        out += [f"<blockquote>{escape(e)}</blockquote>" for e in f.evidence[:2]]
        out.append("</article>")
    if report.unchecked:
        items = "".join(f"<li>{escape(u)}</li>" for u in report.unchecked)
        out.append(f'<article class="review"><h3>Not checked: read these yourself</h3><ul>{items}</ul></article>')
    out.append(f"<p>{escape(report.corpus_note)}</p>")
    return "".join(out)


def make_server(address: tuple[str, int], corpus: Corpus, password: str, audit: AuditLog | None = None) -> ThreadingHTTPServer:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"CLAIMCHECK_PASSWORD must be set, with at least {MIN_PASSWORD} characters")
    expected = b"Basic " + base64.b64encode(f"claimcheck:{password}".encode())
    busy = threading.Lock()  # one check at a time: bounds memory, and the audit log has a single writer

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "claimcheck", ""
        timeout = 30

        def reply(self, code: int, body: str, kind: str = "text/plain", **headers: str) -> None:
            raw = body.encode()
            self.send_response(code)
            for k, v in {
                "Content-Type": f"{kind}; charset=utf-8", "Content-Length": str(len(raw)), "Cache-Control": "no-store",
                "Content-Security-Policy": _CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                **{k.replace("_", "-"): v for k, v in headers.items()},
            }.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def allowed(self) -> bool:
            if hmac.compare_digest(self.headers.get("Authorization", "").encode("latin-1", "replace"), expected):
                return True
            self.reply(401, "Sign in required.", WWW_Authenticate='Basic realm="claimcheck"')
            return False

        def do_GET(self) -> None:
            if self.path == "/health":
                self.reply(200, "ok")
            elif self.allowed():
                if self.path == "/":
                    self.reply(200, PAGE.replace("%d", str(len(corpus)), 1), "text/html")
                else:
                    self.reply(404, "Not found.")

        def do_POST(self) -> None:
            if not self.allowed():
                return
            if self.path != "/check":
                return self.reply(404, "Not found.")
            if self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
                return self.reply(403, "Cross-site requests are not allowed.")
            length = self.headers.get("Content-Length", "")
            if not (length.isascii() and length.isdigit()):
                return self.reply(411, "Length required.")
            if int(length) > MAX_UPLOAD:
                self.close_connection = True
                return self.reply(413, "The file is too large (limit 5 MB).")
            try:
                text = read_document(self.rfile.read(int(length)))
            except BadInput as e:
                return self.reply(400, str(e))
            if not busy.acquire(timeout=20):
                return self.reply(503, "Another brief is being checked. Please try again shortly.")
            try:
                report = Verifier(corpus, audit=audit).check_text(text)
            except Exception as e:  # say nothing of the brief in logs
                print(f"check failed: {type(e).__name__}", file=sys.stderr)
                return self.reply(500, "The check failed. Nothing was verified.")
            finally:
                for c in corpus.cases:  # caches would otherwise grow until every case is held twice
                    c.clear_caches()
                busy.release()
            self.reply(200, render_html(report), "text/html")

        def log_message(self, *args) -> None:
            pass

    server = ThreadingHTTPServer(address, Handler)
    server.daemon_threads = True
    return server


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", default="data/insc")
    ap.add_argument("--audit", help="audit log of its own; never share one with the command line tool")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    try:
        corpus = Corpus.from_dir(args.corpus)
        if not len(corpus):
            raise ValueError(f"no cases found in {args.corpus}")
        audit = AuditLog(args.audit) if args.audit else None
        server = make_server((args.host, args.port), corpus, os.environ.get("CLAIMCHECK_PASSWORD", ""), audit)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
