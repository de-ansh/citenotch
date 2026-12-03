"""Benchmark harness: labelled filings in, per-error-type detection numbers out.

Each line of cases.jsonl: {"id", "label", "tags": [...], "text"} where label is one of
ok | fake_case | fake_quote | wrong_holding | mismatched_cite. Exactly one citation per example.

Two systems are scored side by side:
  * claimcheck: the full verifier
  * existence-only: what a basic cite-checker does (does the citation exist in the corpus?)
so the value of quote- and proposition-level checking is measured, not asserted.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from .extract import extract_claims
from .models import SEVERITY, Status
from .verify import Verifier

LABELS = ["fake_case", "mismatched_cite", "fake_quote", "wrong_holding"]
_CATEGORY = {
    Status.NOT_FOUND: "fake_case",
    Status.CITATION_MISMATCH: "mismatched_cite",
    Status.QUOTE_MISMATCH: "fake_quote",
    Status.PROPOSITION_UNSUPPORTED: "wrong_holding",
    Status.CITATION_EXISTS: "review",
    Status.NEEDS_REVIEW: "review",
    Status.VERIFIED: "ok",
}


def load_cases(path: str | Path) -> list[dict]:
    p = Path(path)
    if p.is_dir():
        p = p / "cases.jsonl"
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _predict_full(v: Verifier, case: dict) -> str:
    v.corpus.hidden = case.get("citer")  # else a genuine quotation is found in the judgment it was taken from
    try:
        report = v.check_text(case["text"])
    finally:
        v.corpus.hidden = None
    if not report.findings:
        return "no_claims"
    return _CATEGORY[report.worst]


def _predict_existence_only(v: Verifier, text: str) -> str:
    claims = extract_claims(text)
    if not claims:
        return "no_claims"
    for c in claims:
        if v.corpus.lookup(c.citation.key) is None:
            return "fake_case"
    return "ok"


def _score(cases: list[dict], preds: list[str]) -> dict:
    by_label: dict[str, dict] = defaultdict(lambda: {"n": 0, "flagged": 0, "accused": 0, "exact": 0})
    by_tag: dict[str, dict] = defaultdict(lambda: {"errors": 0, "caught": 0, "ok": 0, "ok_flagged": 0, "accused": 0})
    for case, pred in zip(cases, preds):
        label = case["label"]
        flagged = pred != "ok"
        row = by_label[label]
        row["n"] += 1
        row["flagged"] += int(flagged)
        accused = pred in LABELS  # named as an error, not only held for a person to review
        row["accused"] += int(accused)
        if label != "ok":
            row["exact"] += int(pred == label)
        for tag in case.get("tags", []):
            t = by_tag[tag]
            t["accused"] += int(accused)
            if label == "ok":
                t["ok"] += 1
                t["ok_flagged"] += int(flagged)
            else:
                t["errors"] += 1
                t["caught"] += int(flagged)
    bad_n = sum(r["n"] for k, r in by_label.items() if k != "ok")
    bad_flagged = sum(r["flagged"] for k, r in by_label.items() if k != "ok")
    ok = by_label.get("ok", {"n": 0, "flagged": 0, "accused": 0})
    return {
        "per_label": {k: dict(v) for k, v in by_label.items()},
        "per_tag": {k: dict(v) for k, v in by_tag.items()},
        "detection_recall": bad_flagged / bad_n if bad_n else 0.0,
        "false_accusation_rate": ok["accused"] / ok["n"] if ok["n"] else 0.0,
        "false_positive_rate": ok["flagged"] / ok["n"] if ok["n"] else 0.0,
    }


def run(verifier: Verifier, cases: list[dict]) -> dict:
    full = [_predict_full(verifier, c) for c in cases]
    base = [_predict_existence_only(verifier, c["text"]) for c in cases]
    return {
        "n": len(cases),
        "real": any("citer" in c for c in cases),
        "claimcheck": _score(cases, full),
        "existence_only": _score(cases, base),
        "misses": [
            {"id": c["id"], "label": c["label"], "predicted": p, "tags": c.get("tags", [])}
            for c, p in zip(cases, full)
            if (c["label"] == "ok") != (p == "ok")
        ],
    }


def render(result: dict) -> str:
    cc, eo = result["claimcheck"], result["existence_only"]
    lines = [f"Benchmark: {result['n']} labelled examples", ""]
    lines.append(f"{'error type':<18}{'n':>4}   {'claimcheck caught':>18}   {'existence-only caught':>22}")
    for label in LABELS:
        a, b = cc["per_label"].get(label), eo["per_label"].get(label)
        if not a:
            continue
        lines.append(
            f"{label:<18}{a['n']:>4}   {a['flagged']:>9}/{a['n']:<3} ({a['flagged']/a['n']:>4.0%})"
            f"   {b['flagged']:>11}/{b['n']:<3} ({b['flagged']/b['n']:>4.0%})"
        )
    lines.append("")
    lines.append(f"overall error recall    claimcheck {cc['detection_recall']:.0%}   existence-only {eo['detection_recall']:.0%}")
    for tag, desc in (("hard", "hard (altered quote, negation)"), ("adversarial", "adversarial (reversal w/o negation, paraphrase)")):
        a, b = cc["per_tag"].get(tag), eo["per_tag"].get(tag)
        if a:
            ra = a["caught"] / a["errors"] if a["errors"] else float("nan")
            rb = b["caught"] / b["errors"] if b["errors"] else float("nan")
            fa = f"{a['ok_flagged']}/{a['ok']}" if a["ok"] else "-"
            lines.append(f"{desc:<48} errors caught: claimcheck {ra:.0%}, existence-only {rb:.0%} (n={a['errors']});  correct filings wrongly flagged: {fa}")
    lines.append(f"false-positive rate     claimcheck {cc['false_positive_rate']:.0%}   existence-only {eo['false_positive_rate']:.0%}  (correct filings wrongly flagged)")
    lines.append(f"false accusations       claimcheck {cc['false_accusation_rate']:.0%}   (named as an error, not only held for review)")
    if result["real"]:
        lines += ["", f"{'real judgments, by kind':<26}{'n':>5}{'verified':>10}{'review':>8}{'accused':>9}"]
        for tag, t in sorted(cc["per_tag"].items()):
            n, flagged = t["errors"] + t["ok"], t["caught"] + t["ok_flagged"]
            lines.append(f"{tag:<26}{n:>5}{n - flagged:>10}{flagged - t['accused']:>8}{t['accused']:>9}")
        lines.append("")
    exact = sum(r["exact"] for k, r in cc["per_label"].items() if k != "ok")
    total = sum(r["n"] for k, r in cc["per_label"].items() if k != "ok")
    lines.append(f"exact error-type match  claimcheck {exact}/{total}")
    if result["misses"]:
        lines.append("")
        lines.append("Examples claimcheck got wrong (flagged a correct filing, or missed an error):")
        for m in result["misses"][:20]:
            lines.append(f"  {m['id']:<28} label={m['label']:<16} predicted={m['predicted']}")
    lines.append("")
    lines.append("NOTE: correct examples come from real judgments, but the errors are made by rule or by hand." if result["real"] else "NOTE: examples are synthetic and generated from templates; scores show the mechanics work, not real-world accuracy.")
    return "\n".join(lines)
