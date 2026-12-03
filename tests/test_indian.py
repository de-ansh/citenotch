import pytest

from claimcheck import Corpus, Status, Verifier
from claimcheck.cli import main
from claimcheck.corpus import Case, _cite_key, name_similarity
from claimcheck.extract import extract_claims, find_citations, find_unchecked
from claimcheck.models import Report


@pytest.mark.parametrize(
    "text, name, key",
    [
        ("In Kesavananda Bharati v. State of Kerala, (1973) 4 SCC 225, it held", "Kesavananda Bharati v. State of Kerala", "1973 4 scc 225"),
        ("In Maneka Gandhi vs. Union of India, AIR 1978 SC 597, it held", "Maneka Gandhi v. Union of India", "1978 airsc 597"),
        ("Mamman Khan versus State of Haryana, 2025 INSC 1113", "Mamman Khan v. State of Haryana", "2025 insc 1113"),
        ("Mamman Khan v State of Haryana [2025] 10 S.C.R. 131", "Mamman Khan v. State of Haryana", "2025 10 scr 131"),
        ("Ram Kumar v. State of U.P. & Ors. reported in (2019) 5 SCC (Cri) 12", "Ram Kumar v. State of U.P. & Ors.", "2019 5 scccri 12"),
        ("Ram Kumar v. Union of India, 2019 SCC OnLine Del 77", "Ram Kumar v. Union of India", "2019 scconlinedel 77"),
        ("Ram v. Shyam, 1994 Supp (2) SCC 5", "Ram v. Shyam", "1994 2 supp scc 5"),
        ("[2000] 1 Suppl. SCR 538", "", "2000 1 supp scr 538"),
        ("Ram v. Shyam, AIR (1960) Cal. 477", "Ram v. Shyam", "1960 aircal 477"),
        ("(2000) 6 SCC359", "", "2000 6 scc 359"),
        ("(2021) SCC Online SC 94", "", "2021 scconlinesc 94"),
        ("[1973] Supp. S.C.R. 1", "", "1973 supp scr 1"),
        ("as settled in A.I.R. 1978 Supreme Court 597", "", "1978 airsc 597"),
    ],
)
def test_indian_formats(text, name, key):
    (c,) = find_citations(text)
    assert (c.case_name, c.key) == (name, key)


def test_parallel_citations_share_a_name_but_the_next_authority_does_not():
    text = "Maneka Gandhi v. Union of India, (1978) 1 SCC 248 : AIR 1978 SC 597; (1973) 4 SCC 225"
    assert [c.case_name for c in find_citations(text)] == ["Maneka Gandhi v. Union of India"] * 2 + [""]


def test_other_citations_are_not_part_of_the_claim():
    text = "Procedure must be fair and reasonable: Maneka Gandhi v. Union of India, (1978) 1 SCC 248 : AIR 1978 SC 597."
    assert all("AIR" not in c.text and "SCC" not in c.text for c in extract_claims(text))


def test_us_citations_still_parse_next_to_indian_ones():
    text = "Smith v. Jones, 123 F.3d 456 (9th Cir. 1999). Ram v. Shyam, 2026 INSC 668."
    assert [c.key for c in find_citations(text)] == ["123 f3d 456", "2026 insc 668"]


def test_plain_years_and_statutes_are_not_citations():
    assert find_citations("The Act of 1973 and Section 4 were amended in 2025 by Parliament.") == []


def _verifier():
    case = Case("k", "Mamman Khan versus State of Haryana", [_cite_key("2025 INSC 1113"), _cite_key("[2025] 10 S.C.R. 131")],
                "SC", 2025, "Separate trial of a legislator without legal reason is unfair to the accused.")
    return Verifier(Corpus([case]))


@pytest.mark.parametrize(
    "cite, status",
    [
        ("Mamman Khan v. State of Haryana, 2025 INSC 1113", Status.VERIFIED),
        ("Mamman Khan v. State of Haryana, [2025] 10 SCR 131", Status.VERIFIED),
        ("2025 INSC 1113", Status.VERIFIED),
        ("Mamman Khan v. State of Haryana, 2025 INSC 1114", Status.CITATION_MISMATCH),
        ("Mamman Khan v. State of Haryana, (2025) 8 SCC 10", Status.NEEDS_REVIEW),  # corpus holds no SCC numbers
        ("Fake Person v. Nobody, 2026 INSC 99999", Status.NOT_FOUND),
        ("2026 INSC 99999", Status.NOT_FOUND),
    ],
)
def test_indian_verification(cite, status):
    text = f"Separate trial of a legislator without legal reason is unfair to the accused. {cite}."
    assert _verifier().check_text(text).worst is status


def test_bare_resolving_citation_with_no_claim_needs_review():
    assert _verifier().check_text("2025 INSC 1113.").worst is Status.NEEDS_REVIEW


def test_nothing_checked_is_never_verified(tmp_path):
    assert Report("x", [], "").worst is Status.NEEDS_REVIEW
    f = tmp_path / "brief.txt"
    f.write_text("No authority is cited here.", encoding="utf-8")
    assert main(["check", str(f)]) == 1


def test_two_cases_sharing_a_citation_are_told_apart_by_name():
    key = _cite_key("2023 INSC 108")
    cases = [Case(n, n, [key], "SC", 2023, "x") for n in ("Asha versus Bharat Mills", "Chand versus Deepa Steel")]
    v = Verifier(Corpus(cases))
    for name in ("Asha v. Bharat Mills", "Chand v. Deepa Steel"):
        assert v.corpus.lookup(key, name).name.split()[0] == name.split()[0]
    assert v.check_text("2023 INSC 108 governs.").worst is Status.NEEDS_REVIEW


@pytest.mark.parametrize(
    "cited, held",  # pairs from real judgments
    [
        ("Secunderabad Club v. CIT", "SECUNDRABAD CLUB ETC. versus C.I.T.-V ETC."),
        ("M.K. Ranjitsinh v. Union of India", "M K RANJITSINH & ORS. versus UNION OF INDIA & ORS."),
        ("This Court in Ravindra Pratap Shahi v. State of UP and Ors.", "RAVINDRA PRATAP SHAHI versus STATE OF U.P. & ORS."),
        ("V.S. Palanivel v. P. Sriram", "V.S. PALANIVEL versus P. SRIRAM, CS, LIQUIDATOR, ETC."),
        ("GMR Warora Energy Ltd. v. CERC", "GMR WARORA ENERGY LIMITED versus CENTRAL ELECTRICITY REGULATORY COMMISSION (CERC) & ORS."),
        ("R. Nagaraj v. Rajmani", "R. NAGARAJ (DEAD) THROUGH LRS. AND ANOTHER versus RAJAMANI AND OTHERS"),
    ],
)
def test_same_case_spelled_differently(cited, held):
    assert name_similarity(cited, held) >= 0.6


@pytest.mark.parametrize(
    "cited, held",
    [
        ("Ram Kumar v. State of Bihar", "SHYAM KUMAR versus STATE OF BIHAR"),
        ("Ram Kumar v. State of Bihar", "RAM KUMAR versus STATE OF PUNJAB"),
        ("Ram Kumar v. State of U.P.", "RAM KUMAR versus STATE OF MADHYA PRADESH"),
        ("LRs and Others v. The Special Deputy Collector", "SUBBA REDDY (DIED) BY L.RS. versus THE SPECIAL DEPUTY COLLECTOR"),
    ],
)
def test_different_or_incomplete_names_are_not_a_match(cited, held):
    assert name_similarity(cited, held) < 0.6


def test_an_initial_v_is_not_versus():
    assert find_citations("Asha Rao v. V. Rajamani, 2025 INSC 5")[0].case_name == "Asha Rao v. V. Rajamani"
    assert find_citations("ASHA RAO V. BHARAT MILLS, 2025 INSC 5")[0].case_name == "ASHA RAO v. BHARAT MILLS"


@pytest.mark.parametrize("ref", ["2023:DHC:123-DB", "JT (2002) 8 SC 69", "2008 (6) SCALE 415", "(1992) 1 UPLBEC 30",
                                 "1978 Cri LJ 129", "MANU/NL/0438/2019", "Unknown Person (supra)", "Ibid.", "123 F.3d at 460", "Fake Person v. Nobody"])
def test_unchecked_references_stop_a_pass(ref):
    text = ("Separate trial of a legislator without legal reason is unfair to the accused. "
            f"Mamman Khan v. State of Haryana, 2025 INSC 1113. The same was said in {ref} as well.")
    report = _verifier().check_text(text)
    assert [f.status for f in report.findings] == [Status.VERIFIED]
    assert report.unchecked and report.worst is Status.NEEDS_REVIEW


def test_titles_dates_and_already_cited_names_are_not_unchecked():
    text = (
        "Asha Rao v. Bharat Mills\n\nIn Mamman Khan v. State of Haryana, 2025 INSC 1113 : [2025] 10 SCR 131, decided on 12 September 2025, "
        "Section 223 of the 1973 Act was read. Mamman Khan v. State of Haryana governs at 10 a.m. today."
    )
    assert find_unchecked(text) == []
    assert find_citations("2015:INSC:934")[0].key == "2015 insc 934"
    assert find_citations("(2015)17 SCC 713")[0].key == "2015 17 scc 713"


SUPRA = "Fair trial matters. Mamman Khan v. State of Haryana, (2025) 8 SCC 10 : 2025 INSC 1113. "


@pytest.mark.parametrize("ref", ["Mamman Khan (supra)", "In Mamman Khan, supra", "Mamman Khan v. State of Haryana (Supra)"])
def test_supra_repeats_the_earlier_citation(ref):
    c = find_citations(SUPRA + f"{ref} says so.")[-1]
    assert (c.key, c.case_name) == ("2025 insc 1113", "Mamman Khan v. State of Haryana")
    assert "supra" not in " ".join(find_unchecked(SUPRA + f"{ref} says so.")).lower()


@pytest.mark.parametrize("text", [
    "Mamman Khan (supra) says so. Mamman Khan v. State of Haryana, 2025 INSC 1113.",  # nothing earlier
    SUPRA + "Other Person (supra) says so.",
    "Asha Rao v. Bharat Mills, 2025 INSC 1. Asha Rao v. Chand Steel, 2025 INSC 2. Asha Rao (supra) says so.",
    "Asha Rao v. Bharat Mills, 2024 INSC 1. Asha Rao v. Bharat Mills, 2025 INSC 2. Asha Rao (supra) says so.",
    SUPRA + "State of Punjab (supra) says so.",
    SUPRA + "As noted supra.",
])
def test_unclear_supra_stays_unchecked(text):
    assert not any("supra" in c.raw for c in find_citations(text))
    assert any("supra" in u for u in find_unchecked(text))


def test_a_supra_claim_is_really_checked():
    v = _verifier()
    text = ("Separate trial of a legislator without legal reason is unfair to the accused. Mamman Khan v. State of Haryana, 2025 INSC 1113. "
            "Municipal water charges must be refunded with nine percent interest. Mamman Khan (supra).")
    assert [f.status for f in v.check_text(text).findings] == [Status.VERIFIED, Status.PROPOSITION_UNSUPPORTED]


def test_a_citation_with_nothing_attached_only_exists():
    report = _verifier().check_text("Mamman Khan v. State of Haryana, 2025 INSC 1113.")
    assert report.worst is Status.CITATION_EXISTS
