# Synthetic Test Fixtures

All files in this directory are **fictional synthetic test inputs** created specifically to exercise negative validation cases (`T02` and `T03`) because the supplied baseline `data/raw/practice-data.csv` (`RUN-0001` to `RUN-0024`) contains zero missing or invalid values.

- `t02-missing-values.csv` — Blank `duration_seconds`, `stage`, and `run_id` (`RUN-9001`, `RUN-9002`, blank row).
- `t02-empty-input.csv` — 0-byte empty file.
- `t03-constraint-violation.csv` — Negative duration (`-15`), invalid `status` (`archived`), invalid `stage` (`cancelled`), malformed `version` (`v4`), malformed `run_id` (`9105`), and duplicate `run_id` (`RUN-9101`).