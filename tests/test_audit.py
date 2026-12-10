import json
from pathlib import Path

import pytest

from claimcheck import AuditLog, Corpus, Verifier, verify_chain

CORPUS = Path(__file__).resolve().parent.parent / "data" / "corpus"


def test_chain_verifies_and_resumes_across_instances(tmp_path):
    p = tmp_path / "audit.jsonl"
    AuditLog(p).append("a", {"x": 1})
    AuditLog(p).append("b", {"y": 2})  # a new instance continues the chain
    ok, msg = verify_chain(p)
    assert ok, msg
    assert "2 entries" in msg


def test_editing_a_past_entry_is_detected(tmp_path):
    p = tmp_path / "audit.jsonl"
    log = AuditLog(p)
    for i in range(3):
        log.append("e", {"i": i})
    lines = p.read_text().splitlines()
    e = json.loads(lines[1])
    e["data"]["i"] = 99
    lines[1] = json.dumps(e, sort_keys=True)
    p.write_text("\n".join(lines) + "\n")
    ok, msg = verify_chain(p)
    assert not ok and "line 2" in msg


def test_deleting_an_entry_is_detected(tmp_path):
    p = tmp_path / "audit.jsonl"
    log = AuditLog(p)
    for i in range(3):
        log.append("e", {"i": i})
    lines = p.read_text().splitlines()
    p.write_text("\n".join([lines[0], lines[2]]) + "\n")
    ok, _ = verify_chain(p)
    assert not ok


def test_refuses_to_append_to_a_tampered_log(tmp_path):
    p = tmp_path / "audit.jsonl"
    AuditLog(p).append("e", {"i": 1})
    p.write_text(p.read_text().replace('"i": 1', '"i": 2'))
    with pytest.raises(ValueError):
        AuditLog(p)


def test_verifier_writes_one_entry_per_finding_plus_a_document_entry(tmp_path):
    p = tmp_path / "audit.jsonl"
    v = Verifier(Corpus.from_dir(CORPUS), audit=AuditLog(p))
    v.check_text("Courts agree. Pemberton v. Alder Freight, 377 Synth. Rep. 204 (Synth. Cir. 2009).")
    entries = [json.loads(line) for line in p.read_text().splitlines()]
    assert [e["event"] for e in entries] == ["document_checked", "finding"]
    assert entries[0]["data"]["corpus_sha256"] == v.corpus.snapshot_sha256
    assert entries[1]["data"]["status"] == "not_found"
    assert verify_chain(p)[0]
