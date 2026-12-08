"""Compare CiteNotch verifier changes on an unchanged development cohort and corpus."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from claimcheck.bench import _predict_full, load_cases
from claimcheck.corpus import Corpus
from claimcheck.verify import Verifier

LABELS = {"ok", "fake_quote", "wrong_holding"}
PREDICTIONS = LABELS | {"fake_case", "mismatched_cite", "review", "no_claims"}


def cohort(cases, corpus_ids):
    held_out = {c.get("cited") for c in cases if "test" in c.get("tags", [])}
    dev = [c for c in cases if "dev" in c.get("tags", [])]
    if any(not c.get("cited") or c["cited"] in held_out or "test" in c["tags"] for c in dev):
        raise ValueError("development and held-out cited judgments must be disjoint")
    selected = [c for c in dev if c["label"] in LABELS]
    if len({c["id"] for c in selected}) != len(selected):
        raise ValueError("duplicate development example ID")
    included = sorted((c for c in selected if c["cited"] in corpus_ids), key=lambda c: c["id"])
    if not included or {c["label"] for c in included} != LABELS:
        raise ValueError("corpus must cover genuine, altered-quote, and wrong-holding development examples")
    return included, len(selected)


def sha_file(file):
    result = hashlib.sha256()
    with file.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def slice_name(c):
    if c["label"] == "ok":
        return "genuine_quote" if "quote" in c["tags"] else "genuine_claim"
    if c["label"] == "fake_quote":
        return "altered_or_misattributed_quote"
    return "reversal" if "reversed" in c["tags"] else "other_wrong_holding"


def snapshot(cases, candidate_count, corpus_sha, predict):
    cohort_sha = hashlib.sha256(json.dumps(cases, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    rows = {}
    for c in cases:
        rows[c["id"]] = {"label": c["label"], "slice": slice_name(c), "verdict": predict(c)}
    return {"schema": 1, "cohort_sha256": cohort_sha, "corpus_sha256": corpus_sha,
            "eligible_dev_examples": candidate_count, "rows": rows}


def metrics(run):
    grouped = {}
    for row in run["rows"].values():
        counts = grouped.setdefault(row["slice"], Counter())
        counts["total"] += 1
        verdict = row["verdict"]
        counts["cleared"] += verdict == "ok"
        counts["not_cleared"] += verdict != "ok"
        counts["no_claims"] += verdict == "no_claims"
    return {k: dict(v) for k, v in sorted(grouped.items())}


def compare(base, candidate):
    for field in ("schema", "cohort_sha256", "corpus_sha256", "eligible_dev_examples"):
        if base[field] != candidate[field]:
            raise ValueError(f"cannot compare different baselines: {field}")
    if base["rows"].keys() != candidate["rows"].keys():
        raise ValueError("baseline and candidate have different example IDs")
    outcome = {key: [] for key in (
        "new_wrong_passes", "new_genuine_flags", "new_extraction_misses",
        "wrong_passes_now_flagged", "genuine_examples_now_cleared",
    )}
    for item, row in sorted(candidate["rows"].items()):
        before = base["rows"][item]
        if any(row[k] != before[k] for k in ("label", "slice")):
            raise ValueError(f"baseline metadata changed for {item}")
        old, new = before["verdict"], row["verdict"]
        if old not in PREDICTIONS or new not in PREDICTIONS:
            raise ValueError(f"unknown prediction for {item}")
        if old == new:
            continue
        if new == "no_claims":
            outcome["new_extraction_misses"].append(item)
        if row["label"] == "ok":
            if old == "ok" and new != "ok":
                outcome["new_genuine_flags"].append(item)
            if old != "ok" and new == "ok":
                outcome["genuine_examples_now_cleared"].append(item)
        else:
            if old != "ok" and new == "ok":
                outcome["new_wrong_passes"].append(item)
            if old == "ok" and new not in {"ok", "no_claims"}:
                outcome["wrong_passes_now_flagged"].append(item)
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True, help="fixed SQLite corpus snapshot")
    parser.add_argument("--bench", type=Path, default=Path("data/bench_real"))
    parser.add_argument("--against", type=Path, help="compare with a prior snapshot")
    parser.add_argument("--output", type=Path, required=True, help="new file for the snapshot")
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("output exists; choose a fresh filename")
        baseline = json.loads(args.against.read_text(encoding="utf-8")) if args.against else None
        fingerprint = sha_file(args.corpus)
        if baseline and baseline["corpus_sha256"] != fingerprint:
            raise ValueError("cannot compare different baselines: corpus_sha256")
        corpus = Corpus.from_db(args.corpus)
        cases, total = cohort(load_cases(args.bench), {c.id for c in corpus.cases})
        verifier = Verifier(corpus)
        candidate = snapshot(cases, total, fingerprint, lambda case: _predict_full(verifier, case))
        if sha_file(args.corpus) != fingerprint:
            raise ValueError("corpus changed during evaluation")
        changes = compare(baseline, candidate) if baseline is not None else None
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(candidate, f, indent=2)
            f.write("\n")
        print(json.dumps({"evaluated": len(cases), "out_of_corpus": total - len(cases),
                          "by_slice": metrics(candidate), "changes": changes}, indent=2))
        return int(changes is not None and any(changes[key] for key in (
            "new_wrong_passes", "new_genuine_flags", "new_extraction_misses"
        )))
    except (ValueError, KeyError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
