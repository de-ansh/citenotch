# First audit-driven archive backfill

The [coverage audit](coverage-audit.md) identified five unresolved developer-cohort
citations in SCR or INSC form whose exact archive record was absent. Their English judgment
PDF and metadata from the [Supreme Court open archive](https://registry.opendata.aws/indian-supreme-court-judgments/)
are pinned by hash in `data/archive_gap_backfill.json`. The expected cite and both primary
keys must match the archive metadata. The importer does not infer SCC or AIR aliases.

```sh
PYTHONPATH=src python scripts/backfill_archive_gaps.py \
  --baseline /path/to/existing-corpus.db \
  --output /path/to/new-candidate.db \
  --cache /path/to/local-archive-cache
```

Install the existing ingest extra for PDF parsing. The cache can be filled from the pinned
public URLs, or supplied ahead of time with `--offline`. The script refuses to overwrite an
index, skips already-present matching IDs without replacing their text, rejects collisions
and mismatched hashes, and publishes a local candidate only after a before/after audit passes.
No corpus files, cached PDFs, or audit outputs belong in Git.

## Local result

On the same 207 probes, unique matches rose from 26 to 31: two SCR and three INSC
citations now match, with no lost correct matches or newly wrong targets. The local input
held 2,525 records and the candidate holds 2,530. This is a targeted development check,
not an independent accuracy or production coverage estimate. Of the original five cases,
all five had both a published SCR key and a neutral INSC key in their archive metadata.
Most unresolved probes still use SCC numbers or refer to judgments outside this small
index; broader backfill priorities should come from the larger index.
