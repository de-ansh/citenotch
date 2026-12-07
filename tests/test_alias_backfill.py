import hashlib
import importlib
from pathlib import Path

import pytest

from claimcheck import Corpus, Status, Verifier
from claimcheck.corpus import ARCHIVE, Case
from claimcheck.web import render_html


@pytest.fixture
def backfill(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("backfill_scc_scr")


ROW = {"case_id": "2022_13_342_356", "scr": "[2022] 13 SCR 342", "scc": "(2022) 17 SCC 154"}
TEXT = "A party must serve written notice before asking for possession of the property."


def record(**updates):
    fields = dict(id=ROW["case_id"], name="Satyender v. Saroj", citations=["2022 13 scr 342", "2022 insc 839"],
                  court="Supreme Court of India", year=2022, text=TEXT, source=ARCHIVE)
    return Case(**(fields | updates))


def test_exact_scc_alias_and_scr_citation_resolve_to_same_case(backfill, tmp_path):
    incoming = record()
    upgraded = backfill.enrich(Corpus([]), [(ROW, incoming)])
    target = tmp_path / "review.db"
    upgraded.write_db(target)
    corpus = Corpus.open(target)
    assert corpus.lookup("2022 17 scc 154") is corpus.lookup("2022 13 scr 342")
    report = Verifier(corpus).check_text(TEXT + " Satyender v. Saroj, (2022) 17 SCC 154.")
    assert report.worst == Status.VERIFIED
    assert report.findings[0].source.parallel_citation == "(2022) 17 SCC 154"
    assert "Matched via parallel citation: (2022) 17 SCC 154" in render_html(report)
    other = Verifier(corpus).check_text(TEXT + " Satyender v. Saroj, (2022) 17 SCC 155.")
    assert other.worst == Status.NEEDS_REVIEW  # a mapped alias never proves a different SCC number wrong


def test_existing_judgment_keeps_its_text_and_repeated_backfill_is_idempotent(backfill):
    old = record(text="Existing reviewed extraction.", aliases=["2022 airsc 22"], source="")
    incoming = record(decision_date="2022-08-17")
    corpus = Corpus([old])
    for _ in range(2):
        corpus = backfill.enrich(corpus, [(ROW, incoming)])
    assert len(corpus) == 1 and old.text == "Existing reviewed extraction."
    assert old.aliases == ["2022 airsc 22", "2022 17 scc 154"]
    assert old.decision_date == "2022-08-17"


def test_conflicting_alias_or_neutral_number_is_rejected_without_mutation(backfill):
    clean = record()
    conflicting = record(id="another", citations=["2022 17 scc 154"])
    with pytest.raises(ValueError, match="another corpus record"):
        backfill.enrich(Corpus([clean, conflicting]), [(ROW, record())])
    assert clean.aliases == []
    with pytest.raises(ValueError, match="differs from the archive anchor"):
        backfill.enrich(Corpus([record(citations=["2022 13 scr 342", "2022 insc 999"])]), [(ROW, record())])


def test_offline_archive_is_hash_checked_before_parsing(backfill, tmp_path):
    cached = tmp_path / "fixture.pdf"
    digest = hashlib.sha256(b"reviewed").hexdigest()
    with pytest.raises(ValueError, match="missing offline"):
        backfill.read_asset("https://example.invalid", cached, digest, offline=True)
    cached.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="differs from review manifest"):
        backfill.read_asset("https://example.invalid", cached, digest, offline=True)
    cached.write_bytes(b"reviewed")
    assert backfill.read_asset("https://example.invalid", cached, digest, offline=True) == b"reviewed"


def test_published_short_name_is_trusted_only_for_the_exact_reviewed_pair(backfill, tmp_path):
    row = dict(ROW, published_name="R. Dinesh Kumar v. State")
    full = record(name="R. DINESHKUMAR @ DEENA versus STATE REP. BY INSPECTOR OF POLICE & OTHERS")
    corpus = backfill.enrich(Corpus([]), [(row, full)])
    db = tmp_path / "case.db"
    corpus.write_db(db)
    v = Verifier(Corpus.open(db))
    assert v.check_text("R. Dinesh Kumar v. State, (2022) 17 SCC 154.").worst == Status.CITATION_EXISTS
    assert v.check_text("R. Dinesh Kumar v. State, [2022] 13 SCR 342.").worst == Status.CITATION_EXISTS
    assert v.check_text("R. Dinesh Kumar v. State, 2022 INSC 839.").worst != Status.CITATION_EXISTS
    assert v.check_text("Another Party v. State, (2022) 17 SCC 154.").worst != Status.CITATION_EXISTS
