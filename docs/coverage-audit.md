# Citation coverage audit

This read-only command checks whether a fixed set of known citation strings resolves to the
expected judgment record. It does not modify the input corpus, change application verdicts,
send data anywhere, or claim how much of the Supreme Court's history we hold.

```sh
PYTHONPATH=src python scripts/coverage_audit.py \
  --baseline /path/to/baseline-corpus \
  --candidate /path/to/candidate.db \
  --dev-pairs data/bench_real/pairs.jsonl \
  --reviewed data/scr_alias_backfill.json > /tmp/citenotch-coverage.json
```

Use a fixed directory of case JSON files or a closed SQLite snapshot for each corpus. Omit
`--candidate` to inventory one corpus. Either probe source can be used on its own; supply both
to combine them. The report includes digests of the inputs and the deduplicated cohort.
Probes from the benchmark pair file use its deterministic development split. The curated
SCC/SCR rows are from the earlier backfill work, not an independent accuracy test.

## Interpreting the output

- **Inventory:** distinct, non-fictional record IDs by source, court, and record/archive year.
  Duplicate IDs are rejected. Different archive IDs for parallel copies are not deduplicated.
  Text presence is a floor of 20 alphabetic tokens, not proof of good OCR, completeness or language.
- **Probe coverage:** a correct unique target using the primary key or an alias; missing judgment;
  existing judgment with a missing key; an unparsed citation; an ambiguous key; a wrong target;
  or text below the floor. A wrong or ambiguous target takes precedence over missing text,
  and the raw presence of the expected record is also reported. No fuzzy guesses are counted.
- **Backlog:** failures grouped by recommended action, reporter and year. For missing judgments the
  year is from the expected archive ID, not necessarily the decision year or citation year.
  Possible wrong mappings and ambiguous keys rank first, then groups with the most affected IDs.
- **Regression gate:** exit 2 if a candidate loses a previously unique correct match or introduces
  a wrong target on these exact probes. Exit 1 for invalid inputs and 0 for a successful audit.
  A passing gate is not proof that an alias is safe for queries outside the tested cohort.

The probes measure citation-key resolution, not quotation accuracy, pinpoint validity,
legal support, or whether a case is still good law. They were selected from the existing
development benchmark and the five reviewed backfills, not a representative set of filed briefs.
Do not commit outputs from a private cohort, corpora, or legal briefs.

## Initial local comparison

The 207 distinct citation probes matched 16 on the 2,520-record local snapshot and 26 on
the 2,525-record local SCC/SCR backfill snapshot. Ten new matches and no lost correct matches
or new wrong targets were observed. The remaining 181 probes refer to judgments absent from the
backfill snapshot. The largest sample groups use SCC citations for archive years 2011, 2013,
and 2010. This reflects the sampled development pairs and these two local indexes; it is not
a comparison with the separate 12,286-record benchmark index or deployed corpus. Re-run against
a copy of the larger authorized corpus before selecting years for ingestion.
