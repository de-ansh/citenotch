import pytest

from claimcheck import Corpus, Status, Verifier
from claimcheck.corpus import Case, split_submissions

TEXT = """1. Leave granted in this appeal.

2. Learned senior counsel for the appellant submitted that joint trials are the rule and separate trials are rare exceptions.

3. It was further contended that the sanction order is void for want of reasons.

4. We have heard the learned counsel. The prosecution must disclose every statement to the accused before trial."""
CITE = "Asha Rao v. State of Bihar, 2025 INSC 7"


def check(text):
    return Verifier(Corpus([Case("a", "Asha Rao versus State of Bihar", ["2025 insc 7"], "SC", 2025, TEXT)])).check_text(text).findings[0]


def test_split():
    court, argued = split_submissions(TEXT)
    assert [p[0] for p in court.split("\n\n")] == ["1", "4"]
    assert [p[0] for p in argued.split("\n\n")] == ["2", "3"]


def test_headings_open_and_close_the_submissions():
    text = "1. Facts. SUBMISSIONS ON BEHALF OF THE APPELLANT\n\n2. The order is void.\n\n3. Costs follow. ANALYSIS\n\n4. The order stands."
    assert split_submissions(text)[1] == "2. The order is void.\n\n3. Costs follow. ANALYSIS"


@pytest.mark.parametrize("claim", ["Joint trials are the rule and separate trials are rare exceptions.",
                                   'The Court held: "joint trials are the rule and separate trials are rare exceptions".'])
def test_what_counsel_argued_is_not_verified(claim):
    f = check(f"{claim} {CITE}.")
    assert f.status is Status.NEEDS_REVIEW and "counsel" in f.reason


def test_the_courts_own_words_are_verified():
    assert check(f"The prosecution must disclose every statement to the accused before trial. {CITE}.").status is Status.VERIFIED
    assert check(f'It said "must disclose every statement to the accused". {CITE}.').status is Status.VERIFIED
