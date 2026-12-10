# ClaimCheck product benchmark

Run on 2026-12-07 against the code deployed from PR #9, revision `5149fad`. The feature commit `38bfdcd` has the same Git tree. Production returned HTTP 200 at `/health`. Benchmark traffic ran on a local arm64 Mac with Python 3.13.13 against a copy of the 2010–2025 SQLite corpus containing 12,286 judgments.

## Verification accuracy

The held-out Indian Supreme Court set contains 1,048 examples based on passages in later judgments that cite earlier ones. The error cases include controlled alterations and 31 manually constructed reversals. The benchmark splits by cited case. Its labels have not been independently validated by a lawyer.

| Example type | Total | Passed | Held for review | Classified as an error |
| --- | ---: | ---: | ---: | ---: |
| Genuine quote | 132 | 83 | 20 | 29 |
| Genuine claim | 79 | 38 | 32 | 9 |
| Quote with altered wording | 106 | 0 | 0 | 106 |
| Quote taken from another case | 132 | 0 | 0 | 132 |
| Claim taken from another case | 79 | 0 | 6 | 73 |
| Similar claim taken from another case | 67 | 3 | 21 | 43 |
| Reversed claim | 31 | 5 | 23 | 3 |
| Wrong case name | 211 | 0 | 0 | 211 |
| Invented case citation | 211 | 0 | 17 | 194 |

ClaimCheck flagged 829 of 837 seeded errors (99.0%). A citation-existence check flagged 211 of 837 (25.2%) on the same set. ClaimCheck also flagged 90 of 211 genuine examples (42.7%), including 38 classified as errors (18.0%). The wording rule added one review flag on a labelled genuine claim, `ab384486-ok-claim`, and the suite showed no additional seeded errors caught relative to the previously recorded run. Five reversed claims and three similar claims from other cases still passed.

The high detection rate includes easy invented citations and counts a request for review as a detection. It does not establish that a verified claim is legally correct or that a missing authority is invalid. The held-out examples were drawn from cases available in the evaluation corpus.

## Document workflow

Ten original English Supreme Court judgment PDFs, two each from 1950, 1975, 2000, 2023 and 2025, were checked through an authenticated loopback server. The files total 128 physical pages. The same extracted text was submitted separately to check that ingestion produced the same findings. The sample was selected for a spread of years. Judgment PDFs provide a useful document-format stress test, but they do not represent a sample of lawyer-authored briefs.

| Measure | Result |
| --- | --- |
| Successful PDF and text submissions | 20/20 |
| PDFs with the same findings as their extracted-text submissions | 10/10 |
| PDFs whose reported citation pages were within the document | 10/10 |
| PDF latency | 1.05 s median, 4.86 s slowest |
| Extracted-text latency | 0.27 s median |
| Audit chain | 275 entries, intact |

The parser returned 117 findings and 47 unchecked reference strings. Of the 117 findings, 77 were missing from the corpus, 26 were unsupported propositions, 11 required review, two had a citation mismatch and one had a quotation mismatch. These are automated outputs on unlabelled documents. They measure the review burden in this sample. Page checks confirm that the references are in range. Correct placement on the page was not manually graded.

Of the 77 missing-corpus findings, 39 had a citation year before 2010, 35 had a citation year within 2010–2025, and three had no year in the parsed key. SCR/S.C.R. and SCC accounted for 61 of the 77. Older corpus coverage and citation resolution within the current coverage window both contribute to the volume of manual review.

## Follow-up running header cleanup

A local candidate removes standalone SCR running page headers only when the same reporter, volume, year and printed-to-physical page offset agree on at least three pages. The first page is retained. Ordinary inline citations remain available for checking.

| Same ten PDFs | Production baseline | Local candidate |
| --- | ---: | ---: |
| Detected findings | 117 | 95 |
| Missing-from-corpus findings | 77 | 55 |
| Other findings | 40 | 40 |
| Unchecked reference strings | 47 | 40 |
| Successful PDF and text submissions | 20/20 | 20/20 |
| PDF findings matched the equivalent extracted-text submission | 10/10 | 10/10 |
| PDFs whose citation pages were within the document | 10/10 | 10/10 |

The candidate removed 45 running headers across four PDFs. Removing the headers prevented 22 missing-from-corpus alerts on these documents. Genuine citation recall has not been independently graded. The held-out accuracy figures above still describe the deployed verifier and the text fixtures are unaffected by the PDF-specific change.


## Independent review queue

[Review worksheet](verification-review-queue.csv) contains the 98 benchmark disagreements: genuine examples flagged and seeded errors that passed. The worksheet mixes these cases and hides their expected and automated outcomes. It is a triage set, so scores on it do not estimate accuracy on general briefs.

Look up the cited and citing judgment IDs in the case corpus. Record a verdict of `supported`, `contradicted`, `insufficient_context`, or `source_unavailable`, along with the pinpoint passage and any source-edition differences. Resolve independent reviewer disagreements before treating a new label as final. The worksheet IDs are the first 16 hexadecimal characters of the SHA-256 of each benchmark example ID in `data/bench_real/cases.jsonl`. This allows the original labels and predictions to be joined after review.


## Next evaluation phase

- Build an independently reviewed set of complete lawyer-authored briefs with citation spans, expected sources, and acceptable review outcomes. Keep source-missing, unsupported-format and actual error labels distinct.
- Sample genuine quote and claim flags first. Determine how much comes from reporter wording differences, scan errors and proposition matching. Compare any candidate change against both false flags and missed reversals.
- Track citation resolution by reporter and year. The present PDF sample supports prioritizing SCC and SCR aliases and measuring the older-volume gap separately.

## Reproduce

Install the web extra, then run the local harness on up to ten public PDFs. It creates and deletes a disposable account database and audit log, and prints JSON with per-document results.

```sh
python -m pip install -e '.[web]'
python scripts/benchmark_product.py --corpus /path/to/insc.db /path/to/sample-pdfs/*.pdf
python -m claimcheck bench --corpus /path/to/insc.db --bench data/bench_real --tag test --json
```

Corpus SHA-256: `bf8c1b095357c77489edc3a847a0c6b76dd222c1f3391e2f113304d21b50c9c0`.

PDF sample IDs: `1950_1_15_25`, `1950_1_1008_1018`, `1975_1_104_120`, `1975_1_121_126`, `2000_1_1006_1022`, `2000_1_1023_1030`, `2023_10_1001_1009`, `2023_10_1010_1020`, `2025_10_131_151`, `2025_10_152_168`. [Indian Supreme Court Judgments dataset](https://registry.opendata.aws/indian-supreme-court-judgments/)
