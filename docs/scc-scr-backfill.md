# Reviewed SCC/SCR aliases

The first backfill covers five older authorities found in the public-PDF review queue. The published SCR copies of three later judgments print these citations as parallels. The script verifies that each target archive record actually carries the expected SCR citation, then adds the SCC number as an alias, not as a new official citation or a legal verdict.

| SCC | Recorded SCR | Published parallel citation |
| --- | --- | --- |
| (2008) 4 SCC 451 | [2008] 2 SCR 992 | [2023] 10 SCR 1001, Case Law Cited |
| (2015) 1 SCC 553 | [2014] 11 SCR 1001 | [2023] 10 SCR 1001, Case Law Cited |
| (2015) 7 SCC 497 | [2015] 5 SCR 605 | [2025] 10 SCR 131, Case Law Cited |
| (2020) 2 SCC 394 | [2019] 17 SCR 214 | [2025] 10 SCR 152, Case Law Cited |
| (2022) 17 SCC 154 | [2022] 13 SCR 342 | [2025] 10 SCR 152, Case Law Cited |

The [review manifest](../data/scr_alias_backfill.json) records the archive IDs and SHA-256 hashes for the target PDF and metadata. Sources are the [Indian Supreme Court Judgments public archive](https://registry.opendata.aws/indian-supreme-court-judgments/) from Dattam Labs/eCourts (CC BY 4.0). The manifest records reporter references, not commercial reporter text. A published short case name can disambiguate only its exact reviewed SCC/SCR pair, not other citations. CiteNotch checks quotes against the archived SCR copy, which may differ editorially from SCC.

## Build a separate index

From a checkout with the ingest dependencies installed:

    python -m pip install -e '.[ingest]'
    python scripts/backfill_scc_scr.py --corpus data/insc \
      --output data/insc-scr-backfill.db --cache data/cache/scr-backfill

You can pass an existing SQLite index as the input instead. The script will not overwrite an output. A hash mismatch, conflicting citation or failed extraction stops the build. The input index and ingested JSON files are not modified. Use `--offline` with a populated cache for an offline repeat. Run the app with `--corpus data/insc-scr-backfill.db` to try the result. The app never fetches these PDFs during a brief check.

## What improved

On nine public judgment PDFs from the earlier product benchmark, the 2,520-record local corpus matched 15 of 58 SCC/SCR citation occurrences by key. The expanded index matched 34 of 58. These are occurrence counts (repeated references count again), not 19 distinct cases or a measure of legal accuracy. No previously matched SCC/SCR key changed its target on this sample. The PDFs were used to identify these gaps, so the result is not an independent holdout.
