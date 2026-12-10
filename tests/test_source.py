import json
import sqlite3

from claimcheck import Corpus, Verifier
from claimcheck.corpus import ARCHIVE, OFFICIAL_SEARCH, Case
from claimcheck.web import render_html

PASSAGE = "A party must serve written notice before it can ask the court for possession."
CITATION = "Asha Rao v. Bharat Mills, 2024 INSC 5."
BRIEF = f'"{PASSAGE.replace("must", "may")}" {CITATION}'


def case(**updates):
    values = dict(id="2025_10_131_151", name="Asha Rao v. Bharat Mills", citations=["2024 insc 5", "2025 10 scr 131"],
                  court="Supreme Court of India", year=2024, text="Introductory words.\n\n" + PASSAGE,
                  source=ARCHIVE, decision_date="2024-12-15")
    return Case(**(values | updates))


def test_resolved_evidence_carries_traceable_source_into_report_and_html():
    report = Verifier(Corpus([case()])).check_text(BRIEF)
    finding = report.findings[0].to_dict()
    assert finding["status"] == "quote_mismatch"
    source = finding["source"]
    assert source["pdf_url"] == f"{ARCHIVE}/data/pdf/year=2025/english/2025_10_131_151_EN.pdf"
    assert source["citations"] == ["2024 INSC 5", "[2025] 10 SCR 131"]
    assert source["decision_date"] == "2024-12-15"
    assert source["evidence_paragraphs"] == [2]
    html = render_html(report, interactive=True)
    assert f'href="{source["pdf_url"]}" target="_blank" rel="noopener noreferrer"' in html
    assert "paragraph 2 (not a court pinpoint)" in html
    assert "English SCR archive copy" in html


def test_uncertain_attribution_and_ambiguous_text_never_get_a_pinpoint():
    c = case(text=PASSAGE + " " + PASSAGE)
    assert c.judgment_source([PASSAGE]).evidence_paragraphs == [None]
    v = Verifier(Corpus([c]))
    wrong_name = v.check_text("Different Parties v. Other People, 2024 INSC 5.")
    missing = v.check_text("Unknown v. Other, 2025 INSC 9988.")
    assert "source" not in wrong_name.findings[0].to_dict()
    assert "source" not in missing.findings[0].to_dict()
    assert "Not in this corpus" in render_html(missing)
    assert "Open archived judgment PDF" not in render_html(missing)


def test_unknown_origin_cannot_supply_a_link_and_fictional_record_has_no_court_link():
    c = case(source="https://unrelated.invalid/trap")
    report = Verifier(Corpus([c])).check_text(CITATION)
    html = render_html(report)
    assert 'href="' + OFFICIAL_SEARCH + '"' in html and "No direct link in this index" in html
    assert "unrelated.invalid" not in html
    report = Verifier(Corpus([case(synthetic=True)])).check_text(CITATION)
    html = render_html(report)
    assert "Fictional sample" in html and OFFICIAL_SEARCH not in html and ARCHIVE not in html
    assert not case(id="../../not-a-case").judgment_source([]).pdf_url


def test_database_preserves_provenance_and_reads_legacy_index(tmp_path):
    current = tmp_path / "current.db"
    c = case()
    Corpus([c]).write_db(current)
    report = Verifier(Corpus.from_db(current)).check_text(BRIEF)
    assert report.findings[0].to_dict()["source"] == c.judgment_source([PASSAGE]).__dict__
    legacy = tmp_path / "legacy.db"
    with sqlite3.connect(legacy) as con:
        con.execute("CREATE TABLE cases (id, name, court, year, synthetic, citations, aliases, text)")
        con.execute("INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (c.id, c.name, c.court, c.year, False, json.dumps(c.citations), "[]", c.text))
    older = Corpus.from_db(legacy).cases[0].judgment_source([])
    assert older.name == c.name and older.pdf_url == "" and older.decision_date == ""


def test_unchecked_categories_do_not_claim_a_missing_case():
    report = Verifier(Corpus([])).check_text("As held earlier, ibid. Also in 2023:DHC:123.")
    html = render_html(report)
    assert "Short-form reference." in html and "Citation format not supported." in html
    assert "Not in this corpus" not in html


def test_verified_quote_displays_source_wording_in_app_and_reports():
    from claimcheck.report import render_text

    original = "A party must serve written notice, before it can ask the court for possession"
    brief = f'"A PARTY must serve written notice before it can ask the court for possession." {CITATION}'
    report = Verifier(Corpus([case(text="Introduction…\n\n" + original + ".")])).check_text(brief)
    finding = report.to_dict()["findings"][0]
    assert finding["status"] == "verified"
    assert finding["evidence"] == [original]
    assert finding["source"]["evidence_paragraphs"] == [2]
    assert f"<blockquote>{original}</blockquote>" in render_html(report, interactive=True)
    assert original in render_text(report, width=130)


def test_verified_quote_repeated_in_source_does_not_get_a_guessed_excerpt():
    c = case(text=PASSAGE + "\n\n" + PASSAGE.replace("notice before", "notice, before"))
    finding = Verifier(Corpus([c])).check_text(f'"{PASSAGE}" {CITATION}').findings[0].to_dict()
    assert finding["status"] == "verified"
    assert finding["evidence"] == []
    assert finding["source"]["evidence_paragraphs"] == []


def test_ellipsis_shows_separate_source_passages_not_a_spliced_quote():
    first = "A party must serve written notice"
    second = "The court then reviews the application"
    c = case(text=first + " promptly.\n\n" + second + " on the merits.")
    finding = Verifier(Corpus([c])).check_text(f'"{first} […] {second}." {CITATION}').findings[0].to_dict()
    assert finding["status"] == "verified"
    assert finding["evidence"] == [first, second]
    assert finding["source"]["evidence_paragraphs"] == [1, 2]


def test_submissions_only_quote_still_needs_review_but_shows_its_evidence():
    c = case(text="We heard the parties.\n\nCounsel submitted that " + PASSAGE)
    finding = Verifier(Corpus([c])).check_text(f'"{PASSAGE}" {CITATION}').findings[0].to_dict()
    assert finding["status"] == "needs_review"
    assert "counsel's submissions" in finding["reason"]
    assert finding["evidence"] == [PASSAGE.rstrip(".")]
    assert finding["source"]["evidence_paragraphs"] == [2]
