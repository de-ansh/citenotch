from claimcheck.extract import extract_claims, find_citations


def test_basic_citation_fields_and_key():
    cites = find_citations("See Smith v. Jones, 123 F.3d 456, 460 (9th Cir. 1999).")
    assert len(cites) == 1
    c = cites[0]
    assert c.case_name == "Smith v. Jones"
    assert (c.volume, c.reporter, c.page) == ("123", "F.3d", "456")
    assert c.parenthetical == "9th Cir. 1999"
    assert c.key == "123 f3d 456"


def test_multiword_reporter_and_corporate_names():
    cites = find_citations("Acme Corp. v. Doe, 88 F. Supp. 2d 1021 (N.D. Cal. 2000).")
    assert len(cites) == 1
    assert cites[0].case_name == "Acme Corp. v. Doe"
    assert cites[0].reporter == "F. Supp. 2d"
    assert cites[0].page == "1021"


def test_introductory_words_are_not_part_of_the_name():
    text = "The rule appears in Hartwell v. Orrin Logistics, 412 Synth. Rep. 118 (Synth. Cir. 2004)."
    assert find_citations(text)[0].case_name == "Hartwell v. Orrin Logistics"
    text = "Under Hartwell v. Orrin Logistics, 412 Synth. Rep. 118 (Synth. Cir. 2004), owners must inspect."
    assert find_citations(text)[0].case_name == "Hartwell v. Orrin Logistics"


def test_two_citations_found_separately():
    text = (
        "A is true. Smith v. Jones, 1 Synth. Rep. 2 (Synth. Cir. 2001). "
        "B is also true. Brown v. Green, 3 Synth. Rep. 4 (Synth. Cir. 2002)."
    )
    names = [c.case_name for c in find_citations(text)]
    assert names == ["Smith v. Jones", "Brown v. Green"]


def test_bare_citation_sentence_takes_the_previous_sentence_as_its_claim():
    text = "The court held that owners must inspect platforms. Smith v. Jones, 1 Synth. Rep. 2 (Synth. Cir. 2001)."
    (claim,) = extract_claims(text)
    assert "owners must inspect platforms" in claim.text


def test_quotes_are_extracted_including_curly_quotes():
    text = 'As the court said, “owners must inspect the loading dock carefully”. Smith v. Jones, 1 Synth. Rep. 2 (Synth. Cir. 2001).'
    (claim,) = extract_claims(text)
    assert claim.quotes == ["owners must inspect the loading dock carefully"]
    assert "inspect" not in claim.proposition


def test_no_citations_means_no_claims():
    assert extract_claims("Nothing to see here, v. much.") == []


def test_a_heading_without_a_period_does_not_merge_into_the_next_sentence():
    text = (
        "PLAINTIFF'S OPPOSITION TO THE MOTION\n\n"
        "The court held that owners must inspect platforms. Smith v. Jones, 1 Synth. Rep. 2 (Synth. Cir. 2001)."
    )
    (claim,) = extract_claims(text)
    assert "OPPOSITION" not in claim.text
