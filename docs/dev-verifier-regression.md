# Development-only verifier regression check

Use this before changing CiteNotch's quote and holding checks. It measures changed examples, not just totals: a newly missed error fails even if another example improves. It also fails when a previously cleared genuine example gets flagged or when an example that previously produced a finding stops producing one. An extraction miss is not a fix.

The script scores genuine quotes and claims, seeded quote errors and seeded wrong holdings using only the development split. It rejects cited judgments shared by the development and held-out splits. It reports cases excluded because their cited judgments aren't in the selected corpus; excluded cases are not counted as cleared or caught. A baseline and candidate must use the same fixed SQLite corpus and selected examples.

Use the same checkout-independent corpus path and Python environment on both revisions. Keep generated snapshots in an ignored directory; don't commit them.

```sh
mkdir -p data/cache/verifier-runs
# Run on the current baseline checkout:
PYTHONPATH=src python scripts/dev_regression.py --corpus /path/to/insc.db \
  --output data/cache/verifier-runs/baseline.json

# Run from the candidate checkout with the same corpus and saved baseline:
PYTHONPATH=src python scripts/dev_regression.py --corpus /path/to/insc.db \
  --against /path/to/baseline.json --output data/cache/verifier-runs/candidate.json
```

Exit codes: **0** baseline saved or no new regressions; **1** new regression(s), with example IDs in stdout; **2** invalid inputs. A zero exit status does not clear existing misses and is not a release certification.

## First local baseline

On the local 2,525-judgment SCC/SCR backfill index and current verifier, 48 of 645 eligible development examples were covered; 597 were skipped because their cited judgment wasn't indexed. One of 32 seeded errors passed, and seven of 16 genuine examples were not cleared. The sample included only two reversals. This narrow run checks the mechanics and gives a baseline for work on the same index. It is not a legal accuracy estimate. Re-run against the larger fixed corpus before making a release decision; the separate independent review pilot is not used for tuning.
