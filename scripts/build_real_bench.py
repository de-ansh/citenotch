"""Build the real-judgment benchmark from what later Supreme Court judgments say about earlier ones.

    python scripts/build_real_bench.py data/insc.db data/bench_real

A correct example is a claim or quotation that a later judgment attributes to an earlier one, in the later judge's
words. It is never filtered by whether the verifier can match it, or the benchmark would grade itself. Errors are
made from the correct examples. `exclude.txt` in the output directory lists pair or example ids a reader rejected, and
`reversals.jsonl` holds hand-written edits that reverse a claim. Half the cited cases are "dev" (tune on these) and half "test".
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import unicodedata
from pathlib import Path

from claimcheck.corpus import Corpus, name_similarity
from claimcheck.extract import find_citations
from claimcheck.textutil import content_stems, normalise_punct, split_sentences, words

SAYS = r"(?:held|observed|ruled|laid down|reiterated|clarified|opined|concluded)"
_HELD = re.compile(rf"\b{SAYS}\b(?: \w+){{0,4}}? that\b,?\s*")
_BAD = re.compile(r"\b(?:submit|contend|argu|urged|relied|reliance)|\bsupra\b|\bid\.", re.I)
_OPEN = re.compile(rf"\b{SAYS}\b[^“\".]{{0,60}}[“\"](?:\s*\d{{1,3}}\.)?\s*([^“”\"]{{60,400}})")
QUOTE_WORDS = 22
# Single-word changes that alter the legal meaning of a quotation.
SWAPS = {
    "shall": "may", "may": "must", "must": "may", "cannot": "can", "can": "cannot", "not": "also", "only": "even",
    "and": "or", "any": "no", "all": "some", "is": "is not", "are": "are not", "has": "has not", "would": "would not",
}


def clean(s: str) -> str:
    """Remove what the citing PDF added: ligatures, margin letters, paragraph numbers and opening ellipses."""
    s = re.sub(r"([\ufb00-\ufb06])", lambda m: unicodedata.normalize("NFKC", m[1]), s)
    s = re.sub(r"(?<=[a-z,]) [B-H] (?=[a-z])", " ", s)
    s = re.sub(r"^(?:[\s.…]|\d{1,3}(?:\.\d+)*\.?)+", "", s)
    return re.sub(r"(?:[.\s]+\d{1,3}(?:\.\d+)*\.?)$", "", s).rstrip(" .;:,")


def cited(corpus: Corpus, citer, text: str):
    """The one corpus case these citations name, and the citation naming it; None unless there is exactly one."""
    cites = find_citations(text)
    hits = [(x, k) for x in cites if (k := corpus.lookup(x.key, x.case_name))]
    if not cites or len({k.id for _, k in hits}) != 1 or any(x.case_name and x.case_name != hits[0][0].case_name for x in cites):
        return None
    x, k = hits[0]
    if k.id == citer.id or len(x.case_name) <= 8 or name_similarity(x.case_name, k.name) < 0.6:
        return None
    return x, k


def mine(corpus: Corpus) -> list[dict]:
    out, seen = [], set()
    for c in corpus.cases:
        for para in c.court_text.split("\n\n"):
            if not re.search(r"SCC|INSC|SCR|AIR", para):
                continue
            spans = split_sentences(para)
            for a, b in spans:
                s = " ".join(para[a:b].split())
                if not 12 <= len(s.split()) <= 120 or _BAD.search(s) or re.search(r"[\ufb00-\ufb06]\s", s):  # a split word
                    continue
                hit = cited(corpus, c, s)
                if not hit or "AIR" in hit[0].reporter:  # AIR numbers need another word order
                    continue
                x, k = hit
                cite = f"{x.volume} {x.reporter} {x.page}"
                found = {"cited": k.id, "citer": c.id, "name": " ".join(x.case_name.split()), "cite": cite}
                end = s.rfind(x.raw[-6:])
                held = _HELD.search(s, max(0, end))
                # The quotation often runs past the sentence that introduces it.
                quote = _OPEN.search(" ".join(para[a : a + 900].split()), max(0, end))
                if quote and "held that" not in s[: quote.start()] and c.id[:4] >= "2018" and len(clean(quote[1]).split()) >= QUOTE_WORDS:  # older copies carry scanning errors
                    claim = " ".join(clean(quote[1]).split()[:QUOTE_WORDS])
                    if _BAD.search(claim) or re.search(r"counsel|REPORTS|[\ufb00-\ufb06]|\[|SCC| v\.? ", claim):
                        continue
                    found |= {"kind": "quote", "claim": claim}
                elif held and not re.search(r"[“”\"\[]", s[held.end():]) and not find_citations(s[held.end():]):
                    claim = clean(s[held.end():])
                    if len(content_stems(claim)) < 8 or len(claim.split()) > 60 or re.search(r"\b(?:Section|Article|paragraph)$|[‘’]", claim):
                        continue
                    found |= {"kind": "claim", "claim": claim}
                else:
                    continue
                key = (found["kind"], k.id, tuple(words(found["claim"])[:8]))
                if key not in seen:
                    seen.add(key)
                    found["id"] = hashlib.sha256(repr(key).encode()).hexdigest()[:8]
                    out.append(found)
        c.clear_caches()
    return out


def alter(quote: str, rng: random.Random) -> str | None:
    """The quotation with one meaning-bearing word changed."""
    w = quote.split()
    spots = [i for i in range(3, len(w) - 3) if w[i].lower() in SWAPS]
    if not spots:
        return None
    i = rng.choice(spots)
    return " ".join([*w[:i], SWAPS[w[i].lower()], *w[i + 1 :]])


def reverse(claim: str, edit: dict) -> str:
    if claim.count(edit["old"]) != 1:
        raise ValueError(f"{edit['id']}: {edit['old']!r} must appear exactly once in {claim!r}")
    return claim.replace(edit["old"], edit["new"])


def text_of(p: dict, claim: str | None = None, name: str | None = None, cite: str | None = None) -> str:
    claim = claim or p["claim"]
    said = f'observed as follows: "{normalise_punct(claim)}"' if p["kind"] == "quote" else f"held that {claim}"
    return f"In {name or p['name']}, {cite or p['cite']}, this Court {said}."


def build(pairs: list[dict], reversals: dict[str, dict], taken: set[str]) -> list[dict]:
    out = []
    for p in pairs:
        rng = random.Random(p["id"])
        split = "test" if int(hashlib.sha256(p["cited"].encode()).hexdigest(), 16) % 2 else "dev"
        others = [q for q in pairs if q["cited"] != p["cited"]]

        def add(label: str, tag: str, text: str) -> None:
            out.append({"id": f"{p['id']}-{tag}", "label": label, "tags": [split, p["kind"], tag],
                        "cited": p["cited"], "citer": p["citer"], "text": text})

        add("ok", f"ok-{p['kind']}", text_of(p))
        o = rng.choice(others)
        if p["kind"] == "quote":
            if changed := alter(p["claim"], rng):
                add("fake_quote", "altered-word", text_of(p, claim=changed))
            q = rng.choice([q for q in others if q["kind"] == "quote"])
            add("fake_quote", "other-case-quote", text_of(p, claim=q["claim"]))
        else:
            q = rng.choice([q for q in others if q["kind"] == "claim"])
            add("wrong_holding", "other-case-claim", text_of(p, claim=q["claim"]))
            # The hardest swap: the claim about a different case that shares most words with this one.
            mine_ = set(content_stems(p["claim"]))
            near = max((q for q in others if q["kind"] == "claim"),
                       key=lambda q: len(mine_ & set(s := content_stems(q["claim"]))) / len(mine_ | set(s)))
            add("wrong_holding", "similar-claim", text_of(p, claim=near["claim"]))
            if p["id"] in reversals:
                add("wrong_holding", "reversed", text_of(p, claim=reverse(p["claim"], reversals[p["id"]])))
        add("mismatched_cite", "wrong-name", text_of(p, name=o["name"]))
        left = re.split(r"\s+v(?:s|ersus)?\.?\s+", p["name"], flags=re.I)[0]
        right = re.split(r"\s+v(?:s|ersus)?\.?\s+", o["name"], flags=re.I)[-1]
        while (cite := f"({rng.randint(2010, 2024)}) {rng.randint(1, 16)} SCC {rng.randint(1, 900)}") in taken:
            pass
        add("fake_case", "invented", text_of(p, name=f"{left} v. {right}", cite=cite))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("corpus", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    corpus = Corpus.open(args.corpus)
    path = args.out / "exclude.txt"
    exclude = {ln.split()[0] for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()} if path.exists() else set()
    path = args.out / "reversals.jsonl"
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln] if path.exists() else []
    pairs = [p for p in mine(corpus) if p["id"] not in exclude]
    taken = {f"({k[0]}) {k[1]} SCC {k[3]}" for c in corpus.cases for a in [*c.citations, *c.aliases]
             if len(k := a.split()) == 4 and k[2] == "scc"}
    if missing := {r["id"] for r in rows} - {p["id"] for p in pairs}:
        raise SystemExit(f"reversals for claims that no longer exist: {sorted(missing)}")
    cases = [c for c in build(pairs, {r["id"]: r for r in rows}, taken) if c["id"] not in exclude]
    for name, rows in (("pairs.jsonl", pairs), ("cases.jsonl", cases)):
        (args.out / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{len(pairs)} pairs, {len(cases)} examples written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
