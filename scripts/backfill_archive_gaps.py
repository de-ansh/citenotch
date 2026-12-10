"""Stage pinned SCR/INSC judgments and publish a new local index only if the audit passes."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from backfill_scc_scr import read_asset
from claimcheck.corpus import ARCHIVE, Case, Corpus
from coverage_audit import ARCHIVE_ID, compare, inspect, load_probes, parse, scan
from ingest_insc import build

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/archive_gap_backfill.json"


def prepare(row, cache, offline):
    case_id = row["case_id"]
    if not ARCHIVE_ID.fullmatch(case_id):
        raise ValueError("invalid archive record ID")
    year, volume, page, _ = case_id.split("_")
    key, reporter, _ = parse(row["probe"])
    if reporter not in {"scr", "insc"}:
        raise ValueError(f"not a supported archive citation: {case_id}")
    pdf = read_asset(f"{ARCHIVE}/data/pdf/year={year}/english/{case_id}_EN.pdf",
                     cache / f"{case_id}.pdf", row["pdf_sha256"], offline=offline)
    meta = read_asset(f"{ARCHIVE}/metadata/json/year={year}/{case_id}.json",
                      cache / f"{case_id}.json", row["metadata_sha256"], offline=offline)
    _, record, reason, _ = build((case_id, pdf, json.loads(meta)["raw_html"]))
    if not record:
        raise ValueError(f"could not extract {case_id}: {reason}")
    parsed = [parse(citation) for citation in record["citations"]]
    keys = sorted({value[0] for value in parsed if value[0] and value[1] in {"scr", "insc"}})
    if (any(value[0] is None or value[1] not in {"scr", "insc"} for value in parsed)
            or keys != row["keys"] or key not in keys or f"{year} {volume} scr {page}" not in keys):
        raise ValueError(f"archive citations do not match the pinned record: {case_id}")
    return Case(id=case_id, name=record["name"], citations=keys, court=record["court"],
                year=record["year"], text=record["text"], source=ARCHIVE,
                decision_date=record.get("decision_date", ""))


def combine(base, additions):
    records, owners = {}, {}
    for case in base.cases:
        if case.id in records:
            raise ValueError(f"duplicate baseline ID: {case.id}")
        records[case.id] = case
        for key in (*case.citations, *case.aliases):
            owners.setdefault(key, set()).add(case.id)
    for case in additions:
        if case.id in records:
            prior = records[case.id]
            if prior.synthetic or prior.court != case.court or not set(case.citations) <= set(prior.citations):
                raise ValueError(f"existing judgment differs from the pinned identity: {case.id}")
        for key in case.citations:
            if owners.get(key, set()) - {case.id}:
                raise ValueError(f"citation points to another corpus record: {key}")
            owners.setdefault(key, set()).add(case.id)
        records.setdefault(case.id, case)
    return Corpus(list(records.values()))


def stage(baseline, output, cache, offline):
    if os.path.lexists(output):
        raise ValueError("output already exists; choose a new path")
    rows = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if not rows or len({row["case_id"] for row in rows}) != len(rows):
        raise ValueError("archive manifest must contain distinct records")
    cache.mkdir(parents=True, exist_ok=True)
    additions = [prepare(row, cache, offline) for row in rows]
    probes = load_probes([ROOT / "data/bench_real/pairs.jsonl"], [ROOT / "data/scr_alias_backfill.json"])
    targets = {(row["probe"], row["case_id"]) for row in rows}
    probes = sorted(set(probes) | targets)
    base = Corpus.open(baseline)
    try:
        before = inspect(base, probes)
        candidate = combine(base, additions)
        with TemporaryDirectory(dir=output.parent) as directory:
            index = Path(directory) / "candidate.db"
            candidate.write_db(index)
            after = scan(index, probes)
            delta = compare(before, after)
            ready = {(row["citation"], row["expected_case_id"]) for row in after["probes"]
                     if row["status"] == "primary_match"}
            if not delta["gate_passed"] or not targets <= ready:
                raise ValueError("coverage audit did not pass; no candidate was published")
            os.link(index, output)
    finally:
        if base._db is not None:
            base._db.close()
    return {"baseline_count": len(base), "candidate_count": len(candidate), "probes": len(probes),
            "new_correct_matches": len(delta["new_correct_matches"]), "regression_gate_passed": True,
            "pinned_targets_confirmed": len(targets)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="new file; never overwrites")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(stage(args.baseline, args.output, args.cache, args.offline), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"archive backfill stopped: {exc}\n")


if __name__ == "__main__":
    main()
