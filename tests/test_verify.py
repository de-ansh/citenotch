from pathlib import Path

import pytest

from claimcheck import Corpus, Status, Verifier

CORPUS = Path(__file__).resolve().parent.parent / "data" / "corpus"
CITE = "Hartwell v. Orrin Logistics, 412 Synth. Rep. 118 (Synth. Cir. 2004)"


@pytest.fixture(scope="module")
def v():
    return Verifier(Corpus.from_dir(CORPUS))


def worst(v, text):
    return v.check_text(text).worst


def test_accurate_proposition_is_verified(v):
    t = f"The court held that an owner owes independent contractors a duty to inspect loading platforms for latent defects. {CITE}."
    assert worst(v, t) is Status.VERIFIED


def test_exact_quote_with_ellipsis_and_curly_quotes_is_verified(v):
    t = f"The standard: “A property owner who invites ... before work begins.” {CITE}."
    assert worst(v, t) is Status.VERIFIED


def test_unknown_case_is_not_found(v):
    t = "Courts agree on this. Pemberton v. Alder Freight, 377 Synth. Rep. 204 (Synth. Cir. 2009)."
    f = v.check_text(t).findings[0]
    assert f.status is Status.NOT_FOUND
    assert "not in the corpus" in f.reason


def test_real_name_with_wrong_volume_is_a_citation_mismatch(v):
    t = "Courts agree on this. Hartwell v. Orrin Logistics, 419 Synth. Rep. 118 (Synth. Cir. 2004)."
    assert worst(v, t) is Status.CITATION_MISMATCH


def test_real_citation_with_wrong_name_is_a_citation_mismatch(v):
    t = "Courts agree on this. Marlowe v. Sunridge Bank, 412 Synth. Rep. 118 (Synth. Cir. 2004)."
    f = v.check_text(t).findings[0]
    assert f.status is Status.CITATION_MISMATCH
    assert "Hartwell" in f.reason


def test_single_changed_word_in_a_quote_is_caught_and_explained(v):
    t = f'The standard: "A property owner who invites independent contractors onto a loading dock may inspect the structure for hidden hazards before work begins." {CITE}.'
    f = v.check_text(t).findings[0]
    assert f.status is Status.QUOTE_MISMATCH
    assert "must" in f.reason and "may" in f.reason


def test_quote_from_a_different_case_is_flagged_as_misattributed(v):
    t = f'The standard: "A depositor must notify the bank within thirty days of receiving a statement that reflects an unauthorized transfer." {CITE}.'
    f = v.check_text(t).findings[0]
    assert f.status is Status.QUOTE_MISMATCH
    assert "Marlowe" in f.reason


def test_holding_from_another_case_is_unsupported(v):
    t = f"The court held that a dairy operator is liable in nuisance when lagoon runoff contaminates a neighboring stream. {CITE}."
    assert worst(v, t) is Status.PROPOSITION_UNSUPPORTED


def test_negated_holding_is_sent_for_review(v):
    t = f"The court held that an owner owes independent contractors no duty to inspect loading platforms for latent defects. {CITE}."
    assert worst(v, t) is Status.NEEDS_REVIEW


def test_report_worst_status_and_counts(v):
    t = (
        f"The court held that an owner owes independent contractors a duty to inspect loading platforms for latent defects. {CITE}. "
        "Courts agree on this. Pemberton v. Alder Freight, 377 Synth. Rep. 204 (Synth. Cir. 2009)."
    )
    r = v.check_text(t)
    assert r.counts == {"verified": 1, "not_found": 1}
    assert r.worst is Status.NOT_FOUND


def test_short_form_citations_are_called_out_as_unchecked(v):
    t = f"The court held that an owner owes independent contractors a duty to inspect loading platforms for latent defects. {CITE}. Id. at 120."
    report = v.check_text(t)
    assert report.unchecked == ["Id. at 120"]
    assert report.worst is Status.NEEDS_REVIEW


def test_modal_shift_in_an_otherwise_matching_proposition_needs_review(v):
    text = ("A property owner who invites independent contractors onto a loading dock may inspect the structure "
            f"for hidden hazards before work begins. {CITE}.")
    finding = v.check_text(text).findings[0]
    assert finding.status is Status.NEEDS_REVIEW
    assert "where the matching passage uses 'must'" in finding.reason
    assert finding.evidence


def test_equivalent_obligation_wording_still_passes(v):
    text = ("A property owner who invites independent contractors onto a loading dock shall inspect the structure "
            f"for hidden hazards before work begins. {CITE}.")
    assert worst(v, text) is Status.VERIFIED
