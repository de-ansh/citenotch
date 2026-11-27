from pathlib import Path

from claimcheck import Corpus, Verifier
from claimcheck import bench

ROOT = Path(__file__).resolve().parent.parent


def _result():
    cases = bench.load_cases(ROOT / "data" / "bench")
    return bench.run(Verifier(Corpus.from_dir(ROOT / "data" / "corpus")), cases)


def test_every_error_type_is_covered_by_the_benchmark():
    r = _result()
    assert set(bench.LABELS) <= set(r["claimcheck"]["per_label"])


def test_claimcheck_beats_existence_only_checking():
    r = _result()
    assert r["claimcheck"]["detection_recall"] > r["existence_only"]["detection_recall"] + 0.3


def test_no_false_alarms_on_non_adversarial_correct_filings():
    """Regression guard: ordinary correct filings (including ellipsis/curly-quote quotes) must pass."""
    r = _result()
    wrongly_flagged = [m for m in r["misses"] if m["label"] == "ok" and "adversarial" not in m["tags"]]
    assert wrongly_flagged == []


def test_fabricated_and_mismatched_citations_are_always_caught():
    r = _result()["claimcheck"]["per_label"]
    for label in ("fake_case", "mismatched_cite", "fake_quote"):
        assert r[label]["flagged"] == r[label]["n"], label


def test_render_mentions_the_synthetic_data_caveat():
    assert "synthetic" in bench.render(_result())
