import threading
from pathlib import Path

import pytest

from claimcheck import Corpus, Verifier, bench
from claimcheck.cli import main

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    path = tmp_path_factory.mktemp("c") / "with space.db"
    assert main(["index", str(DATA / "corpus"), str(path)]) == 0
    return path


def test_a_database_gives_the_same_reports_as_the_directory(db):
    a, b = Verifier(Corpus.open(DATA / "corpus")), Verifier(Corpus.open(db))
    for case in bench.load_cases(DATA / "bench"):
        assert a.check_text(case["text"]).to_dict() == b.check_text(case["text"]).to_dict()


def test_quote_from_another_case_is_found(db):
    for source in (db, DATA / "corpus"):
        corpus = Corpus.open(source)
        case = corpus.cases[3]
        assert corpus.find_exact_text(case.tokens[20:32]) is case
        assert corpus.find_exact_text("or and not near zebra quux".split()) is None


def test_text_is_released_and_can_be_read_from_another_thread(db):
    case = Corpus.open(db).cases[0]
    first = case.text
    case.clear_caches()
    assert case._text is None
    got = []
    t = threading.Thread(target=lambda: got.append(case.text))
    t.start()
    t.join()
    assert got == [first]


def test_bad_paths(tmp_path):
    bad = tmp_path / "x.db"
    bad.write_bytes(b"not a database at all")
    with pytest.raises(ValueError):
        Corpus.open(bad)
    assert main(["check", "-", "--corpus", str(tmp_path / "missing.db")]) == 2
    assert not (tmp_path / "missing.db").exists()


def test_snapshot_tracks_text_aliases_and_record_order():
    from dataclasses import replace

    first, second, *_ = Corpus.open(DATA / "corpus").cases
    base = Corpus([first, second]).snapshot_sha256
    assert len(base) == 64 and int(base, 16)
    assert Corpus([replace(first), replace(second)]).snapshot_sha256 == base
    assert Corpus([replace(first, text=first.text + " A new sentence."), second]).snapshot_sha256 != base
    assert Corpus([replace(first, aliases=first.aliases + ["2022 insc 10"]), second]).snapshot_sha256 != base
    assert Corpus([second, first]).snapshot_sha256 != base


def test_open_sqlite_snapshot_keeps_its_identity_after_index_replacement(tmp_path):
    from dataclasses import replace

    path = tmp_path / "snapshot.db"
    case = Corpus.open(DATA / "corpus").cases[0]
    initial = Corpus([case])
    initial.write_db(path)
    original = Corpus.open(path)
    changed = Corpus([replace(case, text=case.text + " A new sentence.")])
    changed.write_db(path)
    replacement = Corpus.open(path)
    try:
        assert original.snapshot_sha256 == initial.snapshot_sha256
        assert replacement.snapshot_sha256 == changed.snapshot_sha256
        assert original.snapshot_sha256 != replacement.snapshot_sha256
        assert original.cases[0]._text is None
        assert replacement.cases[0]._text is None
    finally:
        original._db.close()
        replacement._db.close()


def test_snapshot_id_is_in_cli_outputs(db, tmp_path, capsys):
    brief = tmp_path / "brief.txt"
    brief.write_text("No references.")
    snapshot = Corpus.open(db).snapshot_sha256
    flags = ["check", str(brief), "--corpus", str(db)]
    assert main(flags) == 1
    assert f"Corpus snapshot SHA-256: {snapshot}" in capsys.readouterr().out
    assert main(flags + ["--json"]) == 1
    import json
    assert json.loads(capsys.readouterr().out)["corpus_sha256"] == snapshot
