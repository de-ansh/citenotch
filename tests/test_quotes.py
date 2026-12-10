from claimcheck import Corpus, Verifier
from claimcheck.corpus import Case
from claimcheck.models import Status

TEXT = (
    "The sale deed was executed in good faith and c the buyer paid the full price. The blood stained shirt was "
    "recovered under Section 27 b of the Act. Delay alone shall not defeat the claim of the plaintiff."
)
A = Case("a", "Ram Lal versus Shyam Das", ["2015 4 scr 10"], "SC", 2015, TEXT)
QUOTING = Case(
    "b", "Mohan Rao versus State of Goa", ["2019 2 scr 5"], "SC", 2019,
    "In Ram Lal v. Shyam Das, [2015] 4 SCR 10, it was said that the purchaser of a disputed field takes it with all its burdens.",
)
OTHER = Case("c", "Asha Devi versus Union of India", ["2018 1 scr 7"], "SC", 2018,
             "An entirely separate rule governs the pension of a retired railway guard in this country.")


def check(quote, corpus=(A, QUOTING, OTHER)):
    return Verifier(Corpus(list(corpus))).check_text(f'In Ram Lal v. Shyam Das, [2015] 4 SCR 10, this Court observed: "{quote}".').findings[0]


def test_quote_of_two_sentences_is_checked():
    assert check("The sale deed was executed in good faith. The plaintiff must pay costs on alternate days.").status is Status.QUOTE_MISMATCH
    quote = "recovered under Section 27 b of the Act. Delay alone shall not defeat the claim"
    assert check(quote).status is Status.VERIFIED
    assert check(quote.replace("shall not", "shall")).status is Status.QUOTE_MISMATCH
    curly = check("X").claim  # balanced and unbalanced marks must not crash
    assert curly


def test_scanning_noise_is_not_altered_wording():
    assert check("executed in good faith and the buyer paid the full price").status is Status.VERIFIED
    assert check("The bloodstained shirt was recovered under Section").status is Status.VERIFIED


def test_real_changes_still_count():
    for q in ("executed in bad faith and the buyer paid the full price",
              "shirt was recovered under Section 27 of the Act",  # the letter is part of the reference
              "shirt was recovered under Section 27 c of the Act",
              "Delay alone shall defeat the claim of the plaintiff"):
        assert check(q).status is Status.QUOTE_MISMATCH, q


def test_words_found_in_a_case_that_cites_the_cited_one_are_reviewed():
    f = check("the purchaser of a disputed field takes it with all its burdens")
    assert f.status is Status.NEEDS_REVIEW and "may be quoting" in f.reason


def test_words_of_an_unrelated_case_are_still_misattributed():
    f = check("An entirely separate rule governs the pension of a retired railway guard")
    assert f.status is Status.QUOTE_MISMATCH and "Asha Devi" in f.reason


def test_straight_quote_imbalance_does_not_join_the_document():
    text = 'He said 12" was the width. It broke. In Ram Lal v. Shyam Das, [2015] 4 SCR 10, this Court observed: “Delay alone shall not defeat the claim”.'
    f = Verifier(Corpus([A])).check_text(text).findings[0]
    assert f.claim.quotes == ["Delay alone shall not defeat the claim"]


def test_ellipsis_checks_order_even_when_all_the_words_are_real():
    first = "The sale deed was executed in good faith"
    last = "Delay alone shall not defeat the claim"
    assert check(f"{first} … {last}").status is Status.VERIFIED
    finding = check(f"{last} […] {first}")
    assert finding.status is Status.QUOTE_MISMATCH
    assert "not in that order" in finding.reason
    assert finding.evidence == [first, last]  # show the excerpts in source order


def test_ellipsis_cannot_reuse_one_occurrence_or_overlap_it():
    first = "The sale deed was executed"
    for next_part in (first, "deed was executed in good faith"):
        finding = check(f"{first} ... {next_part}")
        assert finding.status is Status.QUOTE_MISMATCH


def test_ellipsis_can_use_a_later_occurrence_after_the_first_anchor():
    from dataclasses import replace

    first = "The sale deed was executed in good faith"
    later = "The buyer paid the full price"
    source = replace(A, text=f"{later}. {first}. The registry recorded the deed. {later}.")
    assert check(f"{first} ... {later}", corpus=(source,)).status is Status.VERIFIED


def test_ellipsis_order_includes_short_anchors_and_does_not_guess_ocr_matches():
    assert check("in good ... The blood stained shirt was recovered").status is Status.VERIFIED
    assert check("The blood stained shirt was recovered ... in good").status is Status.QUOTE_MISMATCH
    assert check("executed in good faith and the buyer paid the full price ... Delay alone shall not defeat the claim").status is Status.NEEDS_REVIEW


def test_leading_and_trailing_ellipses_do_not_require_a_second_anchor():
    assert check("… Delay alone shall not defeat the claim …").status is Status.VERIFIED
