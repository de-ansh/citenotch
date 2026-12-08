"""Prepare and reconcile a blinded reviewer pilot from a frozen held-out run."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

VERDICTS = {"supported", "contradicted", "insufficient_context", "source_unavailable"}
FIELDS = ("item_id", "cited_judgment_id", "citing_judgment_id", "excerpt",
          "verdict", "source_location", "notes")
SLICES = (
    "passed_reversal", "passed_other_error", "flagged_genuine_quote",
    "flagged_genuine_claim", "passed_genuine_control", "flagged_error_control",
)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prepare(cases_text, result_text, cap=5, seed="citenotch-review-v1"):
    if cap < 1:
        raise ValueError("cap must be positive")
    cases = [json.loads(line) for line in cases_text.splitlines() if line.strip()]
    dev_cited = {c.get("cited") for c in cases if "dev" in c["tags"]}
    heldout = {c["id"]: c for c in cases if "test" in c["tags"]}
    if len(heldout) != sum("test" in c["tags"] for c in cases):
        raise ValueError("duplicate held-out example ID")
    if any(not c.get("cited") or c["cited"] in dev_cited for c in heldout.values()):
        raise ValueError("held-out set must have cited judgment IDs disjoint from development")
    result = json.loads(result_text)
    expected = Counter(c["label"] for c in heldout.values())
    scores = result["claimcheck"]["per_label"]
    if result["n"] != len(heldout) or expected != {k: v["n"] for k, v in scores.items()}:
        raise ValueError("benchmark report does not match held-out cases")
    misses = {}
    for m in result["misses"]:
        key = m["id"]
        if (key not in heldout or key in misses or heldout[key]["label"] != m["label"]
                or (m["label"] == "ok") == (m["predicted"] == "ok")):
            raise ValueError(f"invalid disagreement: {key}")
        misses[key] = m["predicted"]
    for label, score in scores.items():
        if sum(heldout[k]["label"] == label for k in misses) != (
            score["flagged"] if label == "ok" else score["n"] - score["flagged"]
        ):
            raise ValueError(f"incomplete disagreement list for {label}")

    pool = {key: [] for key in SLICES}
    for key, c in heldout.items():
        tags = c["tags"]
        if c["label"] == "ok":
            kind = ("flagged_genuine_quote" if "quote" in tags else "flagged_genuine_claim"
                    ) if key in misses else "passed_genuine_control"
        elif key in misses:
            kind = "passed_reversal" if "reversed" in tags else "passed_other_error"
        elif c["label"] in {"wrong_holding", "fake_quote"}:
            kind = "flagged_error_control"
        else:
            continue  # no easy invented citations in the pilot controls
        pool[kind].append(c)

    rows, key_rows, used = [], {}, set()
    counts = {kind: 0 for kind in SLICES}
    for kind in SLICES:
        for c in sorted(pool[kind], key=lambda c: digest(seed + ":" + c["id"])):
            if c["cited"] in used:
                continue
            item = digest(seed + ":item:" + c["id"])[:16]
            if item in key_rows:
                raise ValueError("review item ID collision")
            used.add(c["cited"])
            counts[kind] += 1
            # Keep the worksheet text usable even in spreadsheet apps.
            excerpt = c["text"]
            if excerpt.lstrip().startswith(("=", "+", "-", "@")):
                excerpt = "'" + excerpt
            rows.append(dict(zip(FIELDS, (item, c["cited"], c["citer"], excerpt, "", "", ""))))
            key_rows[item] = {"example_id": c["id"], "slice": kind,
                              "system_cleared": misses.get(c["id"], c["label"]) == "ok"}
            if counts[kind] == cap:
                break
    rows.sort(key=lambda r: digest(seed + ":order:" + r["item_id"]))
    return rows, {"case_sha256": digest(cases_text), "report_sha256": digest(result_text),
                  "seed": seed, "slice_counts": counts, "items": key_rows}


def read_ballot(file, items):
    rows = {}
    with file.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not {"item_id", "verdict", "source_location", "notes"} <= set(reader.fieldnames or ()):
            raise ValueError(f"{file.name}: missing worksheet columns")
        for row in reader:
            item = row["item_id"]
            if item not in items or item in rows:
                raise ValueError(f"{file.name}: invalid or duplicate ID {item!r}")
            verdict = (row["verdict"] or "").strip().lower()
            if verdict and verdict not in VERDICTS:
                raise ValueError(f"{file.name}: invalid verdict for {item}")
            if verdict in {"supported", "contradicted"} and not (row["source_location"] or "").strip():
                raise ValueError(f"{file.name}: add a paragraph or page for {item}")
            if verdict in {"insufficient_context", "source_unavailable"} and not (row["notes"] or "").strip():
                raise ValueError(f"{file.name}: explain why {item} could not be decided")
            rows[item] = verdict
    return rows


def reconcile(items, first, second):
    agreed, waiting, disagreements = {}, [], []
    for item in sorted(items):
        left, right = first.get(item), second.get(item)
        if not left or not right:
            waiting.append(item)
        elif left != right:
            disagreements.append(item)
        else:
            agreed[item] = left
    return {
        "assigned": len(items),
        "waiting_for_two_reviews": waiting,
        "needs_adjudication": disagreements,
        "agreed_verdict_counts": dict(sorted(Counter(agreed.values()).items())),
        "agreed_contradictions_cleared_by_system": [
            item for item, verdict in agreed.items()
            if verdict == "contradicted" and items[item]["system_cleared"]
        ],
        "agreed_supported_not_cleared_by_system": [
            item for item, verdict in agreed.items()
            if verdict == "supported" and not items[item]["system_cleared"]
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    make = commands.add_parser("prepare")
    for name in ("cases", "report", "out"):
        make.add_argument(name, type=Path)
    make.add_argument("--per-slice", type=int, default=5)
    score = commands.add_parser("reconcile")
    for name in ("key", "reviewer_a", "reviewer_b"):
        score.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            # Decode bytes directly so fingerprints also distinguish CRLF and LF inputs.
            rows, key = prepare(args.cases.read_bytes().decode(), args.report.read_bytes().decode(),
                                args.per_slice)
            args.out.mkdir(parents=True, exist_ok=False)
            for name in ("reviewer-a.csv", "reviewer-b.csv"):
                with (args.out / name).open("w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, FIELDS)
                    writer.writeheader()
                    writer.writerows(rows)
            (args.out / "coordinator-key.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
            print(f"{len(rows)} blinded items per reviewer")
        else:
            items = json.loads(args.key.read_text(encoding="utf-8"))["items"]
            if args.reviewer_a.samefile(args.reviewer_b):
                raise ValueError("use two separate reviewer files")
            result = reconcile(items, read_ballot(args.reviewer_a, items), read_ballot(args.reviewer_b, items))
            print(json.dumps(result, indent=2))
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
