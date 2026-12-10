# CiteNotch independent review pilot

This is an error-triage pilot using a frozen historical run, not a new accuracy estimate. It comes before a separate, consented trial on complete briefs. Do not tune on these items and then present the same items as independent test evidence.

## Step 1: Freeze the packet

Use the held-out JSON run from [the product benchmark](product-benchmark.md), or create a new frozen baseline from a known code revision and corpus. Record the code revision, corpus selection and corpus SHA-256 alongside the packet. The packet key records hashes of the exact case and result files. Use source documents and check both the cited and citing judgment if context matters. The two CSVs start identical; send one to each reviewer. Do not share the coordinator key, automated findings or earlier disagreement worksheet with reviewers.

```sh
PYTHONPATH=src python -m claimcheck bench --corpus /path/to/insc.db \
  --bench data/bench_real --tag test --json > held-out-result.json
python scripts/review_pilot.py prepare data/bench_real/cases.jsonl held-out-result.json /path/to/review-packet
```

The historical pilot has 28 items from different cited judgments: all eight seeded errors passed by the verifier, ten flagged genuine examples, five passed genuine controls and five caught quote/holding controls. The worksheet masks these buckets. Some excerpts deliberately misstate a judgment; the CSV is only for evaluation, not legal research.

## Step 2: Two independent reviews

Decide whether the cited judgment supports the quoted words or attributed proposition, in context. Do not use CiteNotch’s answer. Read surrounding paragraphs: distinguish submissions, quotations from prior cases, and the court's own reasoning. Use the [official SCR search](https://scr.sci.gov.in/scrsearch/) or another verified copy of the judgment. The worksheet IDs identify the case records; the item ID identifies that review row and should not change.

- `supported`: the source supports the wording or proposition as attributed. Record the source and paragraph or page.
- `contradicted`: the source shows a material mismatch (including changed wording in a direct quote). Record the source and paragraph or page, and describe the mismatch in notes.
- `insufficient_context`: the source is available but you cannot decide from the evidence. Explain why.
- `source_unavailable`: you could not retrieve the referenced decision or required edition. Explain what you tried. Do not count this as an invented citation.

## Step 3: Reconcile before changing the verifier

```sh
python scripts/review_pilot.py reconcile /path/to/review-packet/coordinator-key.json \
  /path/to/completed-a.csv /path/to/completed-b.csv
```

The output separates awaiting review, reviewer disagreements, agreed contradictions that passed the verifier, and agreed supported items the verifier did not clear. Two reviewers agreeing does not replace checking their cited evidence. A third reviewer should adjudicate disagreements with the source open; do not count missing or undecided cases as passes. Prioritize agreed material contradictions that passed before tuning false flags. Only after that, test with a fresh, independently annotated set of complete briefs and measure both review time and material misses against manual review.
