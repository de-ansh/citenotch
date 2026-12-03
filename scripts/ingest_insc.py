"""Build a corpus of Indian Supreme Court judgments from the AWS open dataset (CC-BY-4.0, Dattam Labs / eCourts).

    pip install -e .[ingest]
    python scripts/ingest_insc.py 2023 2024 2025            # writes data/insc/*.json, caches archives in data/cache

Headnotes are editorial, not the Court's words, so only text after the "Judgment / Order of the Supreme Court" marker
is kept. A judgment without that marker, citation or usable text is skipped and listed, never guessed at.
"""

from __future__ import annotations

import argparse
import html
import io
import json
import logging
import re
import sys
import tarfile
import urllib.request
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

BASE = "https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com"
MIN_WORDS = 100

_START = re.compile(
    r"(?im)^.*\bjudgments?\s*/\s*orders?\s+of\s+the\s+supreme\s+court.*$"
    r"|^.*\bthe\s+(?:following\s+)?(?:judgments?|orders?)\s+of\s+the\s+court\s+(?:was|were)\s+(?:delivered|passed).*$"
)
_END = re.compile(r"(?im)^\s*(?:Result of the case\s*:|[†*]?\s*Headnotes? prepared by)")
_HEADER = re.compile(
    r"^(?:[A-H]|\d{1,4}|(?:\d+\s+)?supreme court reports(?:\s+\[\d{4}\].*)?|(?:\d+\s+)?\[\d{4}\]\s+\d+\s+S\.C\.R\.(?:\s*\d+)?)$", re.I
)
_TITLE = re.compile(r"<strong>(.*?)</strong>\s*-\s*<span class='escrText'>(.*?)</span>", re.S)
_NC = re.compile(r"<span class='ncDisplay'>(.*?)</span>", re.S)
_DATE = re.compile(r"Decision Date\s*:</span>\s*<font[^>]*>\s*\d{2}-\d{2}-(\d{4})")


def _plain(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def parse_metadata(raw_html: str) -> dict | None:
    title, nc, date = _TITLE.search(raw_html), _NC.search(raw_html), _DATE.search(raw_html)
    if not (title and date):
        return None
    cites = [_plain(title[2])] + ([_plain(nc[1])] if nc else [])
    cites = [c for c in cites if c]
    return {"name": _plain(title[1]), "citations": cites, "year": int(date[1])} if cites else None


def clean_judgment(pages: list[str]) -> str | None:
    """The Court's own text as blank-line separated paragraphs, or None if the headnote boundary is not found."""
    pages, notes = [p.partition("\f")[0] for p in pages], [p.partition("\f")[2] for p in pages]
    edge = [[ln.strip() for ln in p.splitlines() if ln.strip()] for p in pages]
    # A short line near the top or bottom of three or more pages is a running header or footer.
    seen = Counter(ln for lines in edge for ln in set(lines[:14] + lines[-3:]))
    kept = []
    for lines in edge:
        last = len(lines) - 3
        kept += [
            ln for i, ln in enumerate(lines)
            if not ((i < 14 or i >= last) and (_HEADER.match(ln) or (seen[ln] >= 3 and len(ln) < 90)))
        ]
    text = "\n".join(kept)
    start = _START.search(text)
    if not start:
        return None
    body = text[start.end():]
    end = _END.search(body)
    body = body[: end.start()] if end else body
    paras: list[list[str]] = [[]]
    number = 0
    for ln in body.splitlines():
        m = re.match(r"(\d{1,3})\.\s", ln)
        if m and number < int(m[1]) <= number + 2:  # one lost number must not stop the numbering
            number = int(m[1])
            paras.append([])
        paras[-1].append(ln)
    out = [" ".join(p) for p in paras if p]
    # Small text goes last, and only from pages after the marker's: before it, small text is headnotes.
    first = next((i for i, p in enumerate(pages) if _START.search(p)), len(pages))
    for note in notes[first + 1 :]:
        out += [" ".join(block.split()) for block in re.split(r"\n\s*\n", _END.split(note)[0]) if block.strip()]
    return "\n\n".join(out)


def pdf_pages(data: bytes) -> list[str]:
    """Page text with footnote numbers removed and small text (footnotes, some block quotes) moved after a form feed.

    Left in place, both would break quote matching; deleting small text would lose words of the Court.
    """
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    pages: list[list[tuple[float, str]]] = []
    for page in PdfReader(io.BytesIO(data)).pages:
        chunks: list[tuple[float, str]] = []
        page.extract_text(visitor_text=lambda t, cm, tm, fd, fs, out=chunks: out.append((fs * abs(tm[3]) * abs(cm[3]), t)))
        pages.append(chunks)
    sizes: Counter = Counter()
    for chunks in pages:
        for size, t in chunks:
            sizes[round(size, 1)] += len(t.strip())
    body = sizes.most_common(1)[0][0] if sizes else 0

    def split(chunks: list[tuple[float, str]]) -> str:
        main, small = [], []
        for size, t in chunks:
            if not t.strip():
                (small if small and main and main[-1] == "\n" else main).append(t)
            elif size >= 0.88 * body:
                main.append(t)
                if small:
                    small.append("\n\n")
            elif size < 0.62 * body:
                main.append(re.sub(r"^\s*\d{1,3}", "", t))
            else:
                small.append(t)
                main.append("\n")
        return "".join(main) + "\f" + "".join(small)

    # shortcut: size thresholds fit the 2023-2025 layout; recheck before ingesting older years
    return [split(chunks) for chunks in pages]


def build(job: tuple[str, bytes, str]) -> tuple[str, dict | None, str]:
    case_id, pdf, raw_html = job
    meta = parse_metadata(raw_html)
    if meta is None:
        return case_id, None, "no citation or date in metadata"
    try:
        text = clean_judgment(pdf_pages(pdf))
    except Exception as e:  # one malformed PDF must not lose the run; it is reported as skipped
        return case_id, None, f"unreadable PDF: {type(e).__name__}"
    if text is None:
        return case_id, None, "no judgment marker (headnotes cannot be separated)"
    if len(text.split()) < MIN_WORDS:
        return case_id, None, "too little text"
    return case_id, {"id": case_id, **meta, "court": "Supreme Court of India", "text": text, "source": BASE, "license": "CC-BY-4.0"}, ""


def fetch(url: str, dest: Path) -> Path:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(".part")
        urllib.request.urlretrieve(url, part)
        part.rename(dest)
    return dest


def jobs(year: int, cache: Path):
    pdfs = fetch(f"{BASE}/data/tar/year={year}/english/english.tar", cache / f"en{year}.tar")
    metas = fetch(f"{BASE}/metadata/tar/year={year}/metadata.tar", cache / f"md{year}.tar")
    with tarfile.open(metas) as mt:
        meta = {Path(m.name).stem: json.load(mt.extractfile(m))["raw_html"] for m in mt if m.isfile() and m.name.endswith(".json")}
    with tarfile.open(pdfs) as pt:
        for m in pt:
            found = re.fullmatch(r"(\w+)_EN\.pdf", Path(m.name).name)  # \w only: the id becomes a file name
            if m.isfile() and found:
                yield found[1], pt.extractfile(m).read(), meta.get(found[1], "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("years", type=int, nargs="+")
    ap.add_argument("--out", type=Path, default=Path("data/insc"))
    ap.add_argument("--cache", type=Path, default=Path("data/cache"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    written, skipped = 0, []
    owner: dict[str, str] = {}
    with ProcessPoolExecutor() as pool:
        for year in args.years:
            for case_id, case, why in pool.map(build, jobs(year, args.cache), chunksize=8):
                if case:
                    clash = [c for c in case["citations"] if c in owner]
                    for c in clash:
                        print(f"warning: {c} is claimed by {owner[c]} and {case_id}", file=sys.stderr)
                    owner.update({c: case_id for c in case["citations"]})
                    (args.out / f"{case_id}.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
                    written += 1
                else:
                    skipped.append((case_id, why))
    print(f"{written} written to {args.out}, {len(skipped)} skipped")
    for case_id, why in skipped:
        print(f"  skipped {case_id}: {why}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
