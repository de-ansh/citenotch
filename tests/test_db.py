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
