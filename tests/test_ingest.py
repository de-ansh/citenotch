import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("ingest", Path(__file__).resolve().parent.parent / "scripts" / "ingest_insc.py")
ingest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ingest)


def test_metadata():
    raw = (
        "<font size='4'> <strong>A &amp; ORS.<span class='fst-italic'> versus </span>STATE OF B </strong>- "
        "<span class='escrText'>[2025] 10 S.C.R. 131</span><span class='ncDisplay'>2025 INSC 1113</span>"
        "<span > Decision Date :</span><font color='green'> 12-09-2025</font>"
    )
    assert ingest.parse_metadata(raw) == {
        "name": "A & ORS. versus STATE OF B", "citations": ["[2025] 10 S.C.R. 131", "2025 INSC 1113"], "year": 2025,
    }
    assert ingest.parse_metadata("") is None


def test_headnotes_headers_and_trailer_are_dropped():
    pages = [
        "Headnotes\nHeld: editorial words.\nJudgment / Order of the Supreme Court\nJudgment\nRao, J.\n1. Leave granted.",
        "134 [2025] 10 S.C.R.\nSupreme Court Reports\nit continues\nacross pages.\n2. Appeal allowed.\n5. Not the next number.",
        "Result of the case: Appeal allowed.\nHeadnotes prepared by: X",
    ]
    text = ingest.clean_judgment(pages)
    assert "editorial" not in text and "Reports" not in text and "Result of" not in text
    assert text.split("\n\n")[1:] == ["1. Leave granted. it continues across pages.", "2. Appeal allowed. 5. Not the next number."]


def test_older_marker_and_missing_marker():
    assert ingest.clean_judgment(["Held: x\nThe Judgment of the Court was delivered by\nRAO, J.\n1. Text."]).endswith("1. Text.")
    assert ingest.clean_judgment(["Held: x\nno marker here"]) is None


def test_small_text_is_kept_after_the_judgment_but_not_from_headnote_pages():
    text = ingest.clean_judgment(
        ["Held: x\fsmall headnote", "Judgment / Order of the Supreme Court\n1. The rule\f", "holds firm.\f1 AIR 1978 SC 597"]
    )
    assert "headnote" not in text
    assert text.endswith("1. The rule holds firm.\n\n1 AIR 1978 SC 597")
