"""Add reviewed SCC/SCR matches from public Supreme Court Reports to a new corpus index.

Only exact manifest records are added. Existing corpus content is preserved. A conflicting
citation, a changed archive file, or a failed extraction stops the build before publication.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from claimcheck.corpus import ARCHIVE, Case, Corpus, _cite_key
from ingest_insc import build

MANIFEST = Path(__file__).resolve().parents[1] / "data" / "scr_alias_backfill.json"
_ID = re.compile(r"[0-9]{4}_[0-9]{1,3}_[0-9]{1,6}_[0-9]{1,6}")
_MAX_BYTES = 32 * 1024 * 1024


def read_asset(url: str, cache_file: Path, digest: str, *, offline: bool) -> bytes:
    if cache_file.is_file():
        with cache_file.open("rb") as handle:
            data = handle.read(_MAX_BYTES + 1)
    elif offline:
        raise ValueError(f"missing offline archive file: {cache_file.name}")
    else:
        with urlopen(url, timeout=25) as response:
            data = response.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"archive file differs from review manifest: {cache_file.name}")
    if not cache_file.is_file():
        cache_file.write_bytes(data)
    return data


def prepare_case(row: dict, cache: Path, *, offline: bool) -> Case:
    case_id = row["case_id"]
    if not _ID.fullmatch(case_id) or not _ID.fullmatch(row["evidence_case_id"]):
        raise ValueError("invalid Supreme Court archive identifier")
    year = case_id[:4]
    pdf = read_asset(f"{ARCHIVE}/data/pdf/year={year}/english/{case_id}_EN.pdf",
                     cache / f"{case_id}.pdf", row["pdf_sha256"], offline=offline)
    metadata = read_asset(f"{ARCHIVE}/metadata/json/year={year}/{case_id}.json",
                          cache / f"{case_id}.json", row["metadata_sha256"], offline=offline)
    _, record, reason, _ = build((case_id, pdf, json.loads(metadata)["raw_html"]))
    if record is None:
        raise ValueError(f"{case_id} could not be extracted: {reason}")
    keys = [_cite_key(citation) for citation in record["citations"]]
    if _cite_key(row["scr"]) not in keys:
        raise ValueError(f"archive metadata does not confirm {row['scr']}")
    return Case(id=case_id, name=record["name"], citations=keys, court=record["court"],
                year=record["year"], text=record["text"], source=record["source"],
                decision_date=record.get("decision_date", ""))


def enrich(corpus: Corpus, additions: list[tuple[dict, Case]]) -> Corpus:
    cases = list(corpus.cases)
    by_id = {case.id: case for case in cases}
    if len(by_id) != len(cases):
        raise ValueError("input corpus has duplicate judgment IDs")
    owners: dict[str, set[str]] = {}
    for case in cases:
        for key in (*case.citations, *case.aliases):
            owners.setdefault(key, set()).add(case.id)
    updates: list[tuple[Case, str, str, str, Case]] = []
    for row, incoming in additions:
        scr, scc = _cite_key(row["scr"]), _cite_key(row["scc"])
        if scr.split()[-2] != "scr" or scc.split()[-2] != "scc" or scr not in incoming.citations:
            raise ValueError(f"invalid or unsupported parallel pair: {row['case_id']}")
        target = by_id.get(incoming.id, incoming)
        current_neutral = {key for key in target.citations if key.split()[-2] == "insc"}
        archive_neutral = {key for key in incoming.citations if key.split()[-2] == "insc"}
        if (target.synthetic or target.court != incoming.court or scr not in target.citations
                or (current_neutral and archive_neutral and current_neutral != archive_neutral)):
            raise ValueError(f"existing corpus record differs from the archive anchor: {incoming.id}")
        if any(owners.get(key, set()) - {incoming.id} for key in (*incoming.citations, scc)):
            raise ValueError(f"parallel citation conflicts with another corpus record: {row['scc']} / {row['scr']}")
        if target is incoming:
            cases.append(target)
            by_id[target.id] = target
        for key in (*incoming.citations, scc):
            owners.setdefault(key, set()).add(target.id)
        updates.append((target, scr, scc, row.get("published_name", ""), incoming))
    # No object changes until every row has passed collision checks.
    for case, scr, scc, name, incoming in updates:
        if scc not in case.citations and scc not in case.aliases:
            case.aliases = [*case.aliases, scc]
        if name:
            case.published_names = {**case.published_names, scr: name, scc: name}
        if case.source in ("", ARCHIVE):
            case.source = ARCHIVE
            case.decision_date = case.decision_date or incoming.decision_date
    return Corpus(cases)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", required=True, type=Path, help="existing SQLite index or directory of ingested case records")
    parser.add_argument("--output", required=True, type=Path, help="new SQLite index; never overwrite")
    parser.add_argument("--cache", required=True, type=Path, help="directory containing or receiving the reviewed archive files")
    parser.add_argument("--offline", action="store_true", help="require all archive files to be in the cache")
    args = parser.parse_args()
    if os.path.lexists(args.output):
        parser.error("output already exists; choose a new path")
    args.cache.mkdir(parents=True, exist_ok=True)
    try:
        rows = json.loads(MANIFEST.read_text(encoding="utf-8"))
        originals = Corpus.open(args.corpus)
        additions = [(row, prepare_case(row, args.cache, offline=args.offline)) for row in rows]
        reviewed = enrich(originals, additions)
        with TemporaryDirectory(dir=args.output.parent) as directory:
            staged = Path(directory) / "index.db"
            reviewed.write_db(staged)
            os.link(staged, args.output)  # publish without overwriting even if another process created the destination
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Backfill stopped: {exc}\n")
    print(f"{len(rows)} reviewed SCC/SCR pairs; added {len(reviewed) - len(originals)} judgments. Wrote {args.output}.")
    for row in rows:
        print(f"  {row['scc']} → {row['scr']} (published in {row['evidence_case_id']})")


if __name__ == "__main__":
    main()
