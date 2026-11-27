"""Generate the synthetic corpus and labelled benchmark.

EVERYTHING HERE IS FICTIONAL. Case names, courts, facts and the 'Synth. Rep.' reporter are invented so that
no real authority is misquoted or mistaken for one. Replace data/corpus with real, licensed or open case law
(e.g. a public-domain opinions dump) to measure real-world behaviour.

Run: python scripts/generate_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Each seed: name, citation (volume, reporter, page), court, year, sentences, and variant material.
#   prop      - a faithful paraphrase of the holding
#   prop_neg  - the same proposition with its polarity reversed
#   quote_alt - sentence 1 with ONE word changed (a classic misquote)
#   quote_fake- plausible-sounding text that is not in the case
#   prop_antonym / prop_paraphrase - adversarial: a reversed holding with NO negation words, and a correct
#                    paraphrase with few shared words. A lexical judge is expected to get these wrong.
SEEDS = [
    dict(
        id="hartwell", name="Hartwell v. Orrin Logistics", vol=412, rep="Synth. Rep.", page=118,
        court="Synth. Cir.", year=2004,
        sentences=[
            "Hartwell, a freight handler, was injured when a loading platform collapsed at the Orrin distribution depot.",
            "A property owner who invites independent contractors onto a loading dock must inspect the structure for hidden hazards before work begins.",
            "The court held that an owner owes independent contractors a duty to inspect loading platforms for latent defects.",
            "Orrin had inspected the platform only once in nine years and kept written maintenance records for none of those years.",
            "The judgment for Hartwell was affirmed, and the damages award of two hundred thousand dollars was left undisturbed.",
        ],
        prop="an owner owes independent contractors a duty to inspect loading platforms for latent defects",
        prop_neg="an owner owes independent contractors no duty to inspect loading platforms for latent defects",
        quote_alt=("must inspect", "may inspect"),
        quote_fake="An owner's duty of reasonable care extends to every contractor present on the premises at any hour",
        prop_antonym="an owner is excused from inspecting loading platforms for latent defects used by independent contractors",
        prop_paraphrase="landowners must check docks for concealed flaws before contractors start working",
    ),
    dict(
        id="marlowe", name="Marlowe v. Sunridge Bank", vol=388, rep="Synth. Rep. 2d", page=341,
        court="Synth. Cir.", year=1998,
        sentences=[
            "Marlowe discovered three unauthorized wire transfers drawn on her business checking account at Sunridge Bank.",
            "A depositor must notify the bank within thirty days of receiving a statement that reflects an unauthorized transfer.",
            "The court held that a bank bears the loss of unauthorized wire transfers when its security procedure was commercially unreasonable.",
            "Sunridge relied on a single static password that had been shared among several tellers for years.",
            "Summary judgment for the bank was reversed and the matter remanded for calculation of the loss.",
        ],
        prop="a bank bears the loss of unauthorized wire transfers when its security procedure was commercially unreasonable",
        prop_neg="a bank never bears the loss of unauthorized wire transfers when its security procedure was commercially unreasonable",
        quote_alt=("thirty days", "ninety days"),
        quote_fake="Banks may disclaim liability for every transfer authenticated by a password regardless of its strength",
        prop_antonym="a bank is shielded from the loss of unauthorized wire transfers when its security procedure was commercially unreasonable",
        prop_paraphrase="banks absorb losses from unapproved electronic payments if their safeguards were commercially unreasonable",
    ),
    dict(
        id="fenwick", name="Fenwick v. Calloway Dairy", vol=301, rep="Synth. Rep.", page=77,
        court="Synth. Dist. Ct.", year=2011,
        sentences=[
            "Neighbors of the Calloway dairy sued over odors and runoff from a manure lagoon built beside Fenwick Creek.",
            "A landowner is liable in nuisance when an operation unreasonably interferes with the use and enjoyment of neighboring property.",
            "The court held that a dairy operator is liable in nuisance when lagoon runoff contaminates a neighboring stream.",
            "Testimony established that nitrate levels downstream rose sharply after the lagoon was expanded in 2008.",
            "The court ordered the lagoon relined and awarded the neighbors modest compensatory damages.",
        ],
        prop="a dairy operator is liable in nuisance when lagoon runoff contaminates a neighboring stream",
        prop_neg="a dairy operator is never liable in nuisance when lagoon runoff contaminates a neighboring stream",
        quote_alt=("unreasonably interferes", "slightly interferes"),
        quote_fake="Agricultural operations are presumed lawful and cannot support a nuisance claim absent proof of intent to harm",
        prop_antonym="a dairy operator is immune from nuisance liability when lagoon runoff contaminates a neighboring stream",
        prop_paraphrase="a dairy farm answers for nuisance if waste from its pond pollutes the creek next door",
    ),
    dict(
        id="okafor", name="Okafor v. Lindgren Software", vol=455, rep="Synth. Rep. 2d", page=902,
        court="Synth. Cir.", year=2016,
        sentences=[
            "Okafor left Lindgren Software to join a competitor and was sued to enforce a two-year restrictive covenant.",
            "A covenant restricting competition is enforceable only to the extent it protects a legitimate business interest of the employer.",
            "The court held that a restrictive covenant covering an entire industry is overbroad and unenforceable.",
            "Lindgren had argued that its source code and client lists justified a nationwide restriction.",
            "The injunction was vacated, and the covenant was narrowed to the employee's former client accounts.",
        ],
        prop="a restrictive covenant covering an entire industry is overbroad and unenforceable",
        prop_neg="a restrictive covenant covering an entire industry is not overbroad and is enforceable",
        quote_alt=("is enforceable only to", "is generally enforceable to"),
        quote_fake="Courts must enforce any covenant that an employee signed voluntarily and with the advice of counsel",
        prop_antonym="a restrictive covenant covering an entire industry is reasonable and fully enforceable",
        prop_paraphrase="a noncompete spanning a whole sector goes too far and will be struck down",
    ),
    dict(
        id="delacroix", name="Delacroix-Imai v. Port Authority of Vance", vol=509, rep="Synth. Rep. 2d", page=15,
        court="Synth. Cir.", year=2019,
        sentences=[
            "A reporter requested ferry safety inspection reports from the Port Authority and was refused.",
            "Records held by a public agency are open to inspection unless a specific statutory exemption applies.",
            "The court held that an agency must disclose safety inspection reports unless a statutory exemption expressly covers them.",
            "The Authority invoked a general interest in confidentiality, which the court found insufficient.",
            "The reports were ordered released with limited redactions for personal identifiers.",
        ],
        prop="an agency must disclose safety inspection reports unless a statutory exemption expressly covers them",
        prop_neg="an agency need not disclose safety inspection reports even when no statutory exemption covers them",
        quote_alt=("unless a specific", "until a specific"),
        quote_fake="Agencies may withhold any record whose release would embarrass an elected official or a senior employee",
        prop_antonym="an agency may withhold safety inspection reports even when a statutory exemption expressly covers them",
        prop_paraphrase="public bodies have to release ferry safety reviews unless the law carves out an exception",
    ),
    dict(
        id="brandt", name="Brandt v. Keystone Mutual Insurance", vol=276, rep="Synth. Rep.", page=640,
        court="Synth. Ct. App.", year=2002,
        sentences=[
            "Brandt's roof was destroyed by hail, and Keystone Mutual delayed its coverage decision for fourteen months.",
            "An insurer owes its policyholder a duty to investigate a claim promptly and to explain any denial in writing.",
            "The court held that an insurer acts in bad faith when it delays a coverage decision without a reasonable basis.",
            "Keystone's claim file showed that the adjuster had completed the inspection within a week.",
            "The verdict for Brandt, including punitive damages, was affirmed on appeal.",
        ],
        prop="an insurer acts in bad faith when it delays a coverage decision without a reasonable basis",
        prop_neg="an insurer never acts in bad faith when it delays a coverage decision without a reasonable basis",
        quote_alt=("claim promptly", "claim eventually"),
        quote_fake="A policyholder who accepts partial payment waives any later claim of delay or bad faith",
        prop_antonym="an insurer acts in good faith when it delays a coverage decision without a reasonable basis",
        prop_paraphrase="an insurer behaves dishonestly if it stalls on deciding coverage and has no good reason",
    ),
    dict(
        id="yamashita", name="Yamashita v. Corvane Hospital", vol=342, rep="Synth. Rep. 2d", page=219,
        court="Synth. Cir.", year=2008,
        sentences=[
            "Yamashita underwent spinal surgery at Corvane Hospital after signing a one-page consent form.",
            "A physician must disclose the material risks of a procedure and the reasonable alternatives to it before obtaining consent.",
            "The court held that a surgeon fails to obtain informed consent when material risks are omitted from the disclosure.",
            "The form mentioned infection but omitted the documented risk of nerve damage that later affected Yamashita.",
            "A new trial on damages was ordered after the jury was misinstructed on causation.",
        ],
        prop="a surgeon fails to obtain informed consent when material risks are omitted from the disclosure",
        prop_neg="a surgeon does not fail to obtain informed consent when material risks are omitted from the disclosure",
        quote_alt=("the material risks", "the common risks"),
        quote_fake="Written consent forms signed by the patient conclusively establish that disclosure was adequate",
        prop_antonym="a surgeon obtains informed consent when material risks are omitted from the disclosure",
        prop_paraphrase="a doctor has not secured valid consent if important dangers were left out when explaining the surgery",
    ),
    dict(
        id="quillfeather", name="Quillfeather v. Brightwater School Board", vol=433, rep="Synth. Rep. 3d", page=58,
        court="Synth. Cir.", year=2021,
        sentences=[
            "Quillfeather, a high school junior, was suspended for a social media post criticizing the school's grading policy.",
            "Schools may regulate off-campus student speech only when it substantially disrupts the educational environment.",
            "The court held that discipline for off-campus criticism of school policy requires proof of substantial disruption.",
            "The board offered testimony that two teachers had briefly discussed the post during a lunch period.",
            "The suspension was expunged from Quillfeather's record and attorney fees were awarded.",
        ],
        prop="discipline for off-campus criticism of school policy requires proof of substantial disruption",
        prop_neg="discipline for off-campus criticism of school policy does not require proof of substantial disruption",
        quote_alt=("substantially disrupts", "slightly disrupts"),
        quote_fake="Student speech that criticizes teachers or administrators loses all constitutional protection once it leaves campus",
        prop_antonym="discipline for off-campus criticism of school policy is permitted without proof of substantial disruption",
        prop_paraphrase="schools must show real disruption before punishing students for criticism made away from school",
    ),
]

# Invented authorities used for fake_case examples (none appear in the corpus).
FAKE_CASES = [
    ("Pemberton v. Alder Freight", 377, "Synth. Rep.", 204, "Synth. Cir. 2009"),
    ("Stanhope v. Greywater Mutual", 421, "Synth. Rep. 2d", 66, "Synth. Cir. 2013"),
    ("Valdivia v. Northgate Dairy Co.", 298, "Synth. Rep.", 411, "Synth. Dist. Ct. 2010"),
    ("Ingram v. Solace Technologies", 466, "Synth. Rep. 2d", 733, "Synth. Cir. 2017"),
    ("Tolliver v. County of Marrow", 515, "Synth. Rep. 3d", 29, "Synth. Cir. 2020"),
    ("Whitcombe v. Harbor Assurance", 289, "Synth. Rep.", 150, "Synth. Ct. App. 2003"),
    ("Abernathy v. Redfield Surgical", 350, "Synth. Rep. 2d", 508, "Synth. Cir. 2009"),
    ("Castellano v. Midvale Union School District", 440, "Synth. Rep. 3d", 91, "Synth. Cir. 2022"),
]


def cite(name: str, vol: int, rep: str, page: int, paren: str) -> str:
    return f"{name}, {vol} {rep} {page} ({paren})"


def seed_cite(s: dict) -> str:
    return cite(s["name"], s["vol"], s["rep"], s["page"], f"{s['court']} {s['year']}")


def cap(s: str) -> str:
    return s[0].upper() + s[1:]


def quote_of(s: dict) -> str:
    return s["sentences"][1].rstrip(".")


def altered_quote(s: dict) -> str:
    old, new = s["quote_alt"]
    q = quote_of(s)
    assert old in q, (s["id"], old)
    return q.replace(old, new, 1)


def frame(kind: str, i: int, prop: str | None = None, quote: str | None = None, citation: str = "") -> str:
    """Wrap a proposition or quote in a filing-style sentence that varies with i."""
    lead = "Defendant's motion should be denied."
    if quote is not None:
        if i % 2 == 0:
            return f'{lead} As the court explained, "{quote}." {citation}.'
        return f'{lead} The governing standard is clear: "{quote}." See {citation}.'
    assert prop is not None
    forms = [
        f"{lead} The court held that {prop}. {citation}.",
        f"{lead} Courts agree that {prop}. See {citation}.",
        f"{lead} Under {citation}, {prop}.",
    ]
    return forms[i % 3]


def build() -> None:
    corpus_dir = ROOT / "data" / "corpus"
    bench_dir = ROOT / "data" / "bench"
    corpus_dir.mkdir(parents=True, exist_ok=True)
    bench_dir.mkdir(parents=True, exist_ok=True)
    for old in corpus_dir.glob("*.json"):
        old.unlink()

    for s in SEEDS:
        record = {
            "id": s["id"],
            "name": s["name"],
            "citations": [f"{s['vol']} {s['rep']} {s['page']}"],
            "court": s["court"],
            "year": s["year"],
            "synthetic": True,
            "text": " ".join(s["sentences"]),
        }
        (corpus_dir / f"{s['id']}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    cases = []
    n = len(SEEDS)
    for i, s in enumerate(SEEDS):
        other = SEEDS[(i + 3) % n]
        neighbour = SEEDS[(i + 1) % n]
        real = seed_cite(s)
        q = quote_of(s)
        words = q.split()
        ellipsis_quote = f"{' '.join(words[:4])} ... {' '.join(words[-4:])}"
        fk = FAKE_CASES[i % len(FAKE_CASES)]
        fake_cite = cite(*fk[:4], fk[4])
        wrong_vol = cite(s["name"], s["vol"] + 7, s["rep"], s["page"], f"{s['court']} {s['year']}")
        wrong_name = cite(neighbour["name"], s["vol"], s["rep"], s["page"], f"{s['court']} {s['year']}")

        def add(variant: str, label: str, text: str, tags: list[str] | None = None) -> None:
            cases.append({"id": f"{s['id']}-{variant}", "label": label, "tags": tags or [], "text": text})

        add("ok-prop", "ok", frame("p", i, prop=s["prop"], citation=real))
        add("ok-quote", "ok", frame("q", i, quote=ellipsis_quote, citation=real).replace('"', "“", 1).replace('."', ".”", 1), ["hard"])
        add("fake-case", "fake_case", frame("p", i, prop=s["prop"], citation=fake_cite))
        add("fake-quote", "fake_quote", frame("q", i, quote=s["quote_fake"], citation=real))
        add("fake-quote-altered", "fake_quote", frame("q", i, quote=altered_quote(s), citation=real), ["hard"])
        add("wrong-holding", "wrong_holding", frame("p", i, prop=other["prop"], citation=real))
        add("wrong-holding-negated", "wrong_holding", frame("p", i, prop=s["prop_neg"], citation=real), ["hard"])
        add("wrong-holding-antonym", "wrong_holding", frame("p", i, prop=s["prop_antonym"], citation=real), ["adversarial"])
        add("ok-paraphrase", "ok", frame("p", i, prop=s["prop_paraphrase"], citation=real), ["adversarial"])
        add("wrong-volume", "mismatched_cite", frame("p", i, prop=s["prop"], citation=wrong_vol))
        add("wrong-name", "mismatched_cite", frame("p", i, prop=s["prop"], citation=wrong_name))

    with (bench_dir / "cases.jsonl").open("w", encoding="utf-8") as fh:
        for c in cases:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"wrote {len(SEEDS)} corpus cases and {len(cases)} benchmark examples")


if __name__ == "__main__":
    build()
