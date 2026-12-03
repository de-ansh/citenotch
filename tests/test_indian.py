import pytest

from claimcheck import Corpus, Status, Verifier
from claimcheck.cli import main
from claimcheck.corpus import Case, _cite_key
from claimcheck.extract import extract_claims, find_citations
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
