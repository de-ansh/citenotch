"""Audit how a fixed set of Indian citations resolves against local corpus snapshots."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from claimcheck.corpus import Corpus
from claimcheck.extract import find_citations
from claimcheck.models import normalise_reporter

ARCHIVE_ID = re.compile(r"((?:19|20)\d\d)_\d+_\d+_\d+")
WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
MATCHES = {"primary_match", "alias_match"}
REMEDIES = {
    "judgment_missing": "add_judgment",
    "citation_key_missing": "review_reporter_mapping",
    "unparseable": "review_parser",
    "ambiguous_key": "disambiguate_key",
    "wrong_target": "repair_key_mapping",
    "insufficient_text": "inspect_source_extraction",
}


def eligible_dev(case_id):
    # Match the frozen split in build_real_bench.py; don't use held-out cases to prioritize fixes.
    return int(hashlib.sha256(case_id.encode()).hexdigest(), 16) % 2 == 0


def load_probes(pairs, reviewed):
    probes = set()
    for path in pairs:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            case_id = item["cited"]
            if not ARCHIVE_ID.fullmatch(case_id):
                raise ValueError("invalid expected archive ID in development pairs")
            if eligible_dev(case_id):
                probes.add((item["cite"].strip(), case_id))
    for path in reviewed:
        for item in json.loads(path.read_text(encoding="utf-8")):
            probes.update((item[key].strip(), item["case_id"]) for key in ("scr", "scc"))
    if not probes or any(not a or not ARCHIVE_ID.fullmatch(b) for a, b in probes):
        raise ValueError("need a nonempty cohort with valid expected archive IDs")
    return sorted(probes)


def parse(raw):
    cites = find_citations(raw)
    if len(cites) != 1:
        return None, "unparsed", None
    cite = cites[0]
    first = cite.key.split()[0]
    year = int(first) if re.fullmatch(r"(?:19|20)\d\d", first) else None
    return cite.key, normalise_reporter(cite.reporter), year


def has_text(case):
    # A floor for visibly empty/tiny extraction, not an OCR or language quality score.
    for count, _ in enumerate(WORD.finditer(case.text or ""), 1):
        if count >= 20:
            return True
    return False


def case_year(case):
    match = ARCHIVE_ID.fullmatch(case.id)
    return int(match[1]) if match else None


def inspect(corpus, probes):
    cases = {}
    readable = {}
    inventory = Counter()
    for c in corpus.cases:
        if c.synthetic:
            continue
        if c.id in cases:
            raise ValueError(f"duplicate non-synthetic record ID {c.id}; inspect the snapshot")
        cases[c.id] = c
        readable[c.id] = has_text(c)
        c.clear_caches()
        inventory[(c.source or "unspecified", c.court or "unspecified", c.year or 0, case_year(c) or 0,
                   readable[c.id])] += 1

    rows = []
    for raw, expected in probes:
        key, reporter, year = parse(raw)
        matches = {c.id: c for c in corpus.at(key) if not c.synthetic} if key else {}
        expected_present = expected in cases
        if key is None:
            status = "unparseable"
        elif len(matches) > 1:
            status = "ambiguous_key"
        elif matches and expected not in matches:
            status = "wrong_target"
        elif not expected_present:
            status = "judgment_missing"
        elif not matches:
            status = "citation_key_missing"
        elif not readable[expected]:
            status = "insufficient_text"
        else:
            status = "primary_match" if key in cases[expected].citations else "alias_match"
        rows.append({"citation": raw, "expected_case_id": expected, "candidate_case_ids": sorted(matches),
                     "expected_record_present": expected_present, "reporter": reporter, "citation_year": year,
                     "archive_year": int(expected[:4]), "status": status})

    buckets = defaultdict(Counter)
    gaps = defaultdict(lambda: [0, set()])
    for row in rows:
        buckets[(row["reporter"], row["citation_year"] or 0)][row["status"]] += 1
        if remedy := REMEDIES.get(row["status"]):
            archive_year = row["archive_year"] if remedy == "add_judgment" else row["citation_year"] or 0
            group = gaps[(remedy, row["reporter"], archive_year)]
            group[0] += 1
            group[1].add(row["expected_case_id"])
    priority = {"repair_key_mapping": 0, "disambiguate_key": 1}
    return {
        "inventory": {"record_ids": len(cases), "text_present": sum(readable.values()),
                      "synthetic_excluded": len(corpus.cases) - len(cases),
                      "by_source_court_and_year": [
                          {"source": source, "court": court, "record_year": year or None,
                           "archive_year": archive or None, "text_present": ok, "records": total}
                          for (source, court, year, archive, ok), total in sorted(inventory.items())]},
        "status_counts": dict(sorted(Counter(r["status"] for r in rows).items())),
        "by_reporter_year": [{"reporter": reporter, "citation_year": year or None, "counts": dict(sorted(counts.items()))}
                             for (reporter, year), counts in sorted(buckets.items())],
        "priorities": [
            {"action": action, "reporter": reporter, "year": year or None,
             "year_basis": "archive" if action == "add_judgment" else "citation",
             "probes": count, "distinct_expected_ids": len(ids)}
            for (action, reporter, year), (count, ids) in sorted(
                gaps.items(), key=lambda item: (priority.get(item[0][0], 2), -len(item[1][1]), -item[1][0], item[0]))],
        "probes": rows,
    }


def compare(baseline, candidate):
    def identity(row):
        return row["citation"], row["expected_case_id"]

    old, new = ({identity(row): row for row in item["probes"]} for item in (baseline, candidate))
    if old.keys() != new.keys():
        raise ValueError("comparison requires identical citation probes")
    lost, wrong, gained = [], [], []
    for pair, after in new.items():
        before = old[pair]
        if before["status"] in MATCHES and after["status"] not in MATCHES:
            lost.append(after)
        if after["status"] == "wrong_target" and (
            before["status"] != "wrong_target" or before["candidate_case_ids"] != after["candidate_case_ids"]
        ):
            wrong.append(after)
        if before["status"] not in MATCHES and after["status"] in MATCHES:
            gained.append(after)
    return {"lost_correct_matches": lost, "introduced_wrong_targets": wrong, "new_correct_matches": gained,
            "gate_passed": not lost and not wrong}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def scan(path, probes):
    corpus = Corpus.open(path)
    try:
        return inspect(corpus, probes)
    finally:
        if corpus._db is not None:
            corpus._db.close()


def snapshot_digest(path):
    digest = hashlib.sha256()
    files = sorted(path.glob("*.json")) if path.is_dir() else [path]
    if not files:
        raise ValueError("corpus directory contains no case JSON files")
    for file in files:
        if path.is_dir():
            digest.update(file.name.encode() + b"\0")
        with file.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        if path.is_dir():
            digest.update(b"\0")
    return digest.hexdigest()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", required=True, type=Path, help="SQLite snapshot or directory of case JSON files")
    p.add_argument("--candidate", type=Path, help="optional second snapshot to compare on identical probes")
    p.add_argument("--dev-pairs", type=Path, action="append", default=[], help="JSONL pairs; held-out IDs are excluded")
    p.add_argument("--reviewed", type=Path, action="append", default=[], help="reviewed SCC/SCR backfill manifest")
    args = p.parse_args(argv)
    try:
        probes = load_probes(args.dev_pairs, args.reviewed)
        result = {"schema": 1, "cohort_sha256": fingerprint(probes), "probe_count": len(probes),
                  "baseline": scan(args.baseline, probes), "baseline_sha256": snapshot_digest(args.baseline)}
        if args.candidate:
            result["candidate"] = scan(args.candidate, probes)
            result["candidate_sha256"] = snapshot_digest(args.candidate)
            result["comparison"] = compare(result["baseline"], result["candidate"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.exit(1, f"coverage audit: {exc}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("comparison", {}).get("gate_passed", True) else 2


if __name__ == "__main__":
    sys.exit(main())
