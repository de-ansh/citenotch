import csv
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "review_pilot", Path(__file__).resolve().parents[1] / "scripts/review_pilot.py"
)
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


def fixture():
    rows = [
        ("a", "wrong_holding", ["claim", "reversed"], "ok"),
        ("b", "wrong_holding", ["claim", "similar-claim"], "ok"),
        ("c", "ok", ["quote"], "fake_quote"),
        ("d", "ok", ["claim"], "review"),
        ("e", "ok", ["quote"], "ok"),
        ("f", "fake_quote", ["quote"], "fake_quote"),
    ]
    cases, misses, scores = [], [], {}
    for key, label, tags, predicted in rows:
        cases.append({"id": key, "label": label, "tags": ["test", *tags],
                      "cited": key, "citer": "case", "text": "Test excerpt."})
        score = scores.setdefault(label, {"n": 0, "flagged": 0})
        score["n"] += 1
        score["flagged"] += predicted != "ok"
        if (label == "ok") != (predicted == "ok"):
            misses.append({"id": key, "label": label, "predicted": predicted})
    return cases, {"n": 6, "claimcheck": {"per_label": scores}, "misses": misses}


def prepare(cases, report):
    return pilot.prepare("\n".join(map(json.dumps, cases)), json.dumps(report))


def test_prepare_is_blind_deterministic_and_preserves_slices():
    cases, report = fixture()
    rows, key = prepare(cases, report)
    assert (rows, key) == prepare(cases, report)
    assert rows == prepare(list(reversed(cases)), report)[0]
    assert len(rows) == 6
    assert key["slice_counts"] == dict.fromkeys(pilot.SLICES, 1)
    assert all(set(r) == set(pilot.FIELDS) and not r["verdict"] for r in rows)
    assert all("expected" not in col and "system" not in col for col in rows[0])
    assert len({r["cited_judgment_id"] for r in rows}) == len(rows)


def test_prepare_rejects_incomplete_misses_and_case_leakage():
    cases, report = fixture()
    report["misses"].pop()
    with pytest.raises(ValueError, match="incomplete"):
        prepare(cases, report)
    cases, report = fixture()
    cases += [dict(cases[0], id="dev-copy", tags=["dev"])]
    with pytest.raises(ValueError, match="disjoint"):
        prepare(cases, report)


def test_reconcile_separates_misses_disagreement_and_pending():
    cases, report = fixture()
    _, key = prepare(cases, report)
    items = key["items"]
    ids = {row["example_id"]: item for item, row in items.items()}
    a = {ids["a"]: "contradicted", ids["b"]: "supported", ids["d"]: "supported",
         ids["e"]: "source_unavailable"}
    b = {ids["a"]: "contradicted", ids["b"]: "contradicted", ids["d"]: "supported",
         ids["e"]: "source_unavailable"}
    got = pilot.reconcile(items, a, b)
    assert got["agreed_contradictions_cleared_by_system"] == [ids["a"]]
    assert got["agreed_supported_not_cleared_by_system"] == [ids["d"]]
    assert got["needs_adjudication"] == [ids["b"]]
    assert set(got["waiting_for_two_reviews"]) == {ids["c"], ids["f"]}
    assert got["agreed_verdict_counts"]["source_unavailable"] == 1


@pytest.mark.parametrize("verdict,location,note,error", [
    ("verified", "p. 4", "", "invalid verdict"),
    ("contradicted", "", "", "paragraph or page"),
    ("source_unavailable", "", "", "explain why"),
    ("supported", "para. 9", "", None),
])
def test_ballot_requires_evidence(tmp_path, verdict, location, note, error):
    file = tmp_path / "reviewer.csv"
    with file.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("item_id", "verdict", "source_location", "notes"))
        writer.writerow(("id", verdict, location, note))
    if error:
        with pytest.raises(ValueError, match=error):
            pilot.read_ballot(file, {"id": {}})
    else:
        assert pilot.read_ballot(file, {"id": {}}) == {"id": verdict}
