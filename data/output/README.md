# Validation Outputs

All files in this directory are **working outputs** generated read-only by `scripts/validate_pipeline.py` against the synthetic inputs in `data/raw/` and `data/synthetic_tests/`.

## Generated Reports

- `t01_validation_report.json` — `T01` normal baseline run on `data/raw/practice-data.csv` with parity comparison against `data/raw/mock-input.json` (`PASS`, exit code `0`).
- `t02_missing_report.json` — `T02a` missing-field run on `data/synthetic_tests/t02-missing-values.csv` (`FAIL`, exit code `1`).
- `t02_empty_report.json` — `T02b` empty-file run on `data/synthetic_tests/t02-empty-input.csv` (`FAIL`, exit code `1`).
- `t03_constraint_report.json` — `T03` constraint-violation run on `data/synthetic_tests/t03-constraint-violation.csv` (`FAIL`, exit code `1`).

## Summary of Changes to Source Data

- **None.** Source files in `data/raw/` are never modified or overwritten (`"input_mutated": false` in every report).
- Missing and invalid values are flagged explicitly with row numbers, `run_id` (when present), field names, and error codes rather than silently replaced or dropped.
- Summary statistics for `duration_seconds` in `T02a` and `T03` are computed strictly over non-missing, non-negative values (`count=2` in `T02a` and `count=5` in `T03`).