import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import backfill_archive_gaps as backfill  # noqa: E402
from claimcheck.corpus import Case, Corpus  # noqa: E402

CASE_ID = "2011_9_371_381"
KEYS = ["2011 9 scr 371", "2011 insc 507"]
BODY = "This is a fictional test text with enough alphabetic words to check the published record has a sufficiently readable body."


def record(id=CASE_ID, keys=None, synthetic=False, aliases=None):
    return Case(id, "Test v. Example", KEYS if keys is None else keys, "Supreme Court of India", 2011, BODY,
                synthetic, aliases or [])


def manifest_row():
    return {"case_id": CASE_ID, "probe": "(2011) 9 SCR 371", "keys": KEYS,
            "pdf_sha256": "f" * 64, "metadata_sha256": "e" * 64}


def test_rejects_conflicting_primary_or_alias():
    for existing in (record("another"), record("another", [], aliases=[KEYS[1]])):
        with pytest.raises(ValueError, match="another corpus record"):
            backfill.combine(Corpus([existing]), [record()])


def test_retains_existing_record_and_never_remaps_its_citations():
    prior = record(aliases=["example alias"])
    candidate = backfill.combine(Corpus([prior]), [record()])
    assert candidate.cases == [prior]
    assert candidate.cases[0].aliases == ["example alias"]
    with pytest.raises(ValueError, match="existing judgment differs"):
        backfill.combine(Corpus([record(keys=[KEYS[0]])]), [record()])


def test_receives_only_pinned_metadata_keys(monkeypatch, tmp_path):
    monkeypatch.setattr(backfill, "read_asset", lambda *args, **kw: b'{"raw_html":""}')
    meta = {"name": "Test v. Example", "citations": ["[2011] 9 SCR 371", "2011 INSC 507"],
            "court": "Supreme Court of India", "year": 2011, "text": BODY}
    monkeypatch.setattr(backfill, "build", lambda _: (CASE_ID, meta, "", None))
    assert backfill.prepare(manifest_row(), tmp_path, True).citations == KEYS
    meta["citations"][1] = "2011 INSC 508"
    with pytest.raises(ValueError, match="pinned record"):
        backfill.prepare(manifest_row(), tmp_path, True)


def test_stage_runs_gate_and_never_replaces_existing_file(monkeypatch, tmp_path):
    baseline, output = tmp_path / "before.db", tmp_path / "after.db"
    Corpus([record("2020_1_1_2", ["2020 insc 12"])]).write_db(baseline)
    orig = baseline.read_bytes()
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps([manifest_row()]))
    monkeypatch.setattr(backfill, "MANIFEST", manifest)
    monkeypatch.setattr(backfill, "prepare", lambda *a: record())
    monkeypatch.setattr(backfill, "load_probes", lambda *a: [("2020 INSC 12", "2020_1_1_2")])
    assert backfill.stage(baseline, output, tmp_path, True)["new_correct_matches"] == 1
    assert baseline.read_bytes() == orig
    with pytest.raises(ValueError, match="already exists"):
        backfill.stage(baseline, output, tmp_path, True)


def test_failed_audit_leaves_no_index(monkeypatch, tmp_path):
    baseline, output = tmp_path / "before.db", tmp_path / "after.db"
    Corpus([]).write_db(baseline)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps([manifest_row()]))
    monkeypatch.setattr(backfill, "MANIFEST", manifest)
    monkeypatch.setattr(backfill, "prepare", lambda *a: record())
    monkeypatch.setattr(backfill, "load_probes", lambda *a: [])
    monkeypatch.setattr(backfill, "compare", lambda *a: {"gate_passed": False})
    with pytest.raises(ValueError, match="coverage audit did not pass"):
        backfill.stage(baseline, output, tmp_path, True)
    assert not output.exists()
