import copy
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "dev_regression", Path(__file__).resolve().parents[1] / "scripts/dev_regression.py"
)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def item(key, label, cited, *extra, split="dev"):
    return {"id": key, "label": label, "cited": cited, "tags": [split, *extra], "text": "Fixture."}


def cases():
    return [
        item("a", "wrong_holding", "r", "reversed"),
        item("b", "fake_quote", "q", "quote"),
        item("c", "ok", "q", "quote"),
        item("d", "ok", "r", "claim"),
        item("e", "wrong_holding", "out-of-corpus"),
        item("f", "wrong_holding", "held-out", split="test"),
        item("g", "fake_case", "q"),
    ]


def test_development_coverage_and_holdout_isolation():
    rows, count = guard.cohort(cases(), {"r", "q", "held-out"})
    assert [c["id"] for c in rows] == ["a", "b", "c", "d"]
    assert count == 5
    with pytest.raises(ValueError, match="disjoint"):
        guard.cohort(cases() + [item("leak", "ok", "r", split="test")], {"r", "q"})
    with pytest.raises(ValueError, match="duplicate"):
        guard.cohort(cases() + [cases()[0]], {"r", "q"})
    with pytest.raises(ValueError, match="must cover"):
        guard.cohort(cases(), {"r"})


def test_changed_examples_are_not_hidden_by_equal_totals():
    rows, total = guard.cohort(cases(), {"r", "q"})
    old = {"a": "wrong_holding", "b": "ok", "c": "ok", "d": "review"}
    new = {"a": "ok", "b": "fake_quote", "c": "review", "d": "ok"}
    base = guard.snapshot(rows, total, "corpus", lambda c: old[c["id"]])
    candidate = guard.snapshot(rows, total, "corpus", lambda c: new[c["id"]])
    result = guard.compare(base, candidate)
    assert result["new_wrong_passes"] == ["a"]
    assert result["wrong_passes_now_flagged"] == ["b"]
    assert result["new_genuine_flags"] == ["c"]
    assert result["genuine_examples_now_cleared"] == ["d"]
    assert not result["new_extraction_misses"]
    assert not any(guard.compare(base, base).values())


def test_missing_extraction_is_a_regression_not_a_fix():
    rows, total = guard.cohort(cases(), {"r", "q"})
    base = guard.snapshot(rows, total, "corpus", lambda _: "ok")
    candidate = copy.deepcopy(base)
    candidate["rows"]["a"]["verdict"] = "no_claims"
    result = guard.compare(base, candidate)
    assert result["new_extraction_misses"] == ["a"]
    assert result["wrong_passes_now_flagged"] == []
    assert guard.metrics(candidate)["reversal"]["no_claims"] == 1


@pytest.mark.parametrize("field", ["schema", "cohort_sha256", "corpus_sha256", "eligible_dev_examples"])
def test_rejects_unlike_baselines(field):
    rows, total = guard.cohort(cases(), {"r", "q"})
    base = guard.snapshot(rows, total, "corpus", lambda _: "ok")
    candidate = dict(base, **{field: "changed"})
    with pytest.raises(ValueError, match=field):
        guard.compare(base, candidate)
