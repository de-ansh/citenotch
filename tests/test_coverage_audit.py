import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import coverage_audit as audit  # noqa: E402
from claimcheck.corpus import Case, Corpus  # noqa: E402

A = "2014_11_1001_1008"
B = "2015_5_605_642"
C = "2019_17_214_246"
SCR = "[2014] 11 SCR 1001"
SCC = "(2015) 1 SCC 553"
NEUTRAL = "2019 INSC 714"
BODY = "This is a fictional test text with enough alphabetic words to exercise the audit floor and keep a record of readability."


def record(id=A, citations=None, aliases=None, text=BODY, synthetic=False):
    return Case(id, "Party v. Party", citations or [], "Court", 2014, text, synthetic, aliases or [],
                source="fixture")


def database(path, *cases):
    Corpus(list(cases)).write_db(path)
    return path


def test_resolutions_distinguish_missing_alias_record_parser_and_text(tmp_path):
    db = database(tmp_path / "corpus.db",
                  record(citations=["2014 11 scr 1001"]),
                  record(B, citations=["2015 5 scr 605"], text=""),
                  record(C, citations=["2019 insc 714"], synthetic=True))
    outcomes = audit.scan(db, [(SCR, A), (SCC, A), (NEUTRAL, C), ("unknown format", A), ("[2015] 5 SCR 605", B)])
    assert [r["status"] for r in outcomes["probes"]] == [
        "primary_match", "citation_key_missing", "judgment_missing", "unparseable", "insufficient_text"]
    assert outcomes["inventory"]["record_ids"] == 2
    assert outcomes["inventory"]["text_present"] == 1
    assert outcomes["inventory"]["synthetic_excluded"] == 1
    assert {r["year_basis"] for r in outcomes["priorities"]} == {"archive", "citation"}


def test_comparison_catches_wrong_targets_and_losses(tmp_path):
    baseline = database(tmp_path / "baseline.db", record(citations=["2014 11 scr 1001"]))
    candidate = database(tmp_path / "candidate.db",
                         record(citations=["2014 11 scr 1001"]),
                         record(B, citations=["2014 11 scr 1001", "2015 1 scc 553"]))
    probes = [(SCR, A), (SCC, A)]
    previous, changed = [audit.scan(db, probes) for db in (baseline, candidate)]
    assert [x["status"] for x in changed["probes"]] == ["ambiguous_key", "wrong_target"]
    result = audit.compare(previous, changed)
    assert not result["gate_passed"]
    assert [r["citation"] for r in result["lost_correct_matches"]] == [SCR]
    assert [r["citation"] for r in result["introduced_wrong_targets"]] == [SCC]


def test_new_alias_is_progress_and_audit_preserves_inputs(tmp_path):
    baseline = database(tmp_path / "baseline.db", record(citations=["2014 11 scr 1001"]))
    candidate = database(tmp_path / "candidate.db", record(citations=["2014 11 scr 1001"], aliases=["2015 1 scc 553"]))
    probes = [(SCR, A), (SCC, A)]
    digests = [audit.snapshot_digest(p) for p in (baseline, candidate)]
    result = audit.compare(audit.scan(baseline, probes), audit.scan(candidate, probes))
    assert result["gate_passed"]
    assert [r["status"] for r in result["new_correct_matches"]] == ["alias_match"]
    assert digests == [audit.snapshot_digest(p) for p in (baseline, candidate)]


def test_dev_cohort_excludes_holdout_and_deduplicates(tmp_path):
    ids = [f"2014_11_{i}_{i+1}" for i in range(1, 30)]
    dev = next(x for x in ids if audit.eligible_dev(x))
    test = next(x for x in ids if not audit.eligible_dev(x))
    p = tmp_path / "pairs.jsonl"
    p.write_text("\n".join(json.dumps({"cited": x, "cite": SCR, "claim": "not exported"}) for x in (dev, dev, test)))
    assert audit.load_probes([p], []) == [(SCR, dev)]


def test_duplicate_public_record_ids_are_rejected(tmp_path):
    db = database(tmp_path / "duplicate.db", record(), record())
    with pytest.raises(ValueError, match="duplicate"):
        audit.scan(db, [(SCR, A)])


def test_cli_nonzero_on_wrong_target(tmp_path):
    baseline = database(tmp_path / "baseline.db", record(citations=["2014 11 scr 1001"]))
    candidate = database(tmp_path / "candidate.db", record(B, citations=["2014 11 scr 1001"]))
    reviewed = tmp_path / "reviewed.json"
    reviewed.write_text(json.dumps([{"case_id": A, "scc": SCC, "scr": SCR}]))
    script = Path(audit.__file__)
    result = subprocess.run([sys.executable, str(script), "--baseline", str(baseline),
                             "--candidate", str(candidate), "--reviewed", str(reviewed)],
                            env={**os.environ, "PYTHONPATH": str(script.parents[1] / "src")},
                            capture_output=True, text=True, check=False)
    assert result.returncode == 2, result.stderr
    assert len(json.loads(result.stdout)["comparison"]["introduced_wrong_targets"]) == 1
