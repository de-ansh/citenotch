"""Measure ClaimCheck's authenticated PDF and text workflow on public judgments."""

from __future__ import annotations

import argparse
import http.client
import json
import math
import secrets
import statistics
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from claimcheck.accounts import Accounts
from claimcheck.audit import AuditLog, verify_chain
from claimcheck.corpus import Corpus
from claimcheck.web import make_server, read_document


def request(connection: http.client.HTTPConnection, path: str, body: bytes, headers: dict[str, str]):
    started = time.perf_counter()
    connection.request("POST", path, body=body, headers=headers)
    response = connection.getresponse()
    payload = response.read()
    return response, payload, (time.perf_counter() - started) * 1000


def run(corpus_path: Path, documents: list[Path]) -> dict:
    rows: list[dict] = []
    started = time.perf_counter()
    corpus = Corpus.open(corpus_path)
    startup_ms = round((time.perf_counter() - started) * 1000)
    with TemporaryDirectory(prefix="claimcheck-product-bench-") as temporary:
        root = Path(temporary)
        accounts = Accounts(root / "accounts.db")
        email, password = "benchmark@example.test", secrets.token_urlsafe(24)
        accounts.use_link(accounts.make_link(email), password)
        audit_path = root / "audit.jsonl"
        with make_server(("127.0.0.1", 0), corpus, accounts, AuditLog(audit_path)) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=90)
            try:
                login, _, _ = request(connection, "/login", urlencode({"email": email, "password": password}).encode(),
                                      {"Content-Type": "application/x-www-form-urlencoded"})
                if login.status != 303:
                    raise RuntimeError(f"Benchmark sign-in failed with HTTP {login.status}")
                headers = {"Cookie": login.getheader("Set-Cookie").split(";", 1)[0], "Accept": "application/json",
                           "Content-Type": "application/octet-stream"}
                for document in documents:
                    data = document.read_bytes()
                    response, payload, elapsed = request(connection, "/check", data, headers)
                    row = {"document": document.name, "bytes": len(data), "pdf_http": response.status,
                           "pdf_ms": round(elapsed, 1)}
                    if response.status == 200:
                        report = json.loads(payload)["report"]
                        text = read_document(data).encode()
                        txt_response, txt_payload, txt_elapsed = request(connection, "/check", text, headers)
                        row.update(pages=report["pdf"]["pages"], unreadable_pages=report["pdf"]["unreadable_pages"],
                                   skipped_running_headers=report["pdf"].get("skipped_running_headers", 0),
                                   findings=len(report["findings"]), unchecked=len(report["unchecked"]),
                                   worst=report["worst"], counts=report["counts"], text_http=txt_response.status,
                                   text_ms=round(txt_elapsed, 1))
                        if txt_response.status == 200:
                            text_report = json.loads(txt_payload)["report"]
                            comparable = {key: val for key, val in report.items() if key not in {"pdf", "findings"}}
                            findings = [{key: val for key, val in finding.items() if key != "pdf_pages"}
                                        for finding in report["findings"]]
                            # Coverage warnings in a PDF are intentionally not inferred from pasted text.
                            comparable.pop("coverage_warnings", None)
                            if report["pdf"]["unreadable_pages"]:
                                comparable.pop("worst")
                                text_report.pop("worst")
                            row["parity"] = {**comparable, "findings": findings} == text_report
                            row["page_references_valid"] = all(
                                1 <= first <= last <= row["pages"]
                                for first, last in (finding["pdf_pages"] for finding in report["findings"])
                            )
                    else:
                        row["error"] = payload.decode()
                    rows.append(row)
            finally:
                connection.close()
                server.shutdown()
                worker.join()
        audit_ok, audit_message = verify_chain(audit_path)
    pdf_times = sorted(row["pdf_ms"] for row in rows)
    return {
        "corpus_cases": len(corpus), "corpus_load_ms": startup_ms, "documents": rows,
        "pdf_median_ms": round(statistics.median(pdf_times), 1),
        "pdf_p95_ms": pdf_times[math.ceil(len(rows) * .95) - 1],
        "audit_ok": audit_ok, "audit_message": audit_message,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", required=True, type=Path)
    parser.add_argument("pdf", type=Path, nargs="+", help="One to ten public, text-based PDF samples")
    args = parser.parse_args()
    if len(args.pdf) > 10:
        parser.error("Use at most ten samples per run to stay within the application's check limit.")
    print(json.dumps(run(args.corpus, args.pdf), indent=2))


if __name__ == "__main__":
    main()
