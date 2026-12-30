# Project Assumptions and Initial Decisions

- **Repository:** `Krishpatel-161-amt/SWYNEX-Set-up-repository-workflow`
- **Date Recorded:** 2026-12-30 
**Context:** Simulated delivery pipeline exercise 

## 1. Data Scope and Hygiene

- **Synthetic inputs only:** All supplied files (`practice-data.csv`, `mock-input.json`, and `data-dictionary.csv`) contain fictional practice data and do not represent real clients, production runs, or personal information.
- **No secrets or credentials:** No API keys, tokens, passwords, or private account data will be committed to this repository or referenced by scripts.
- **Immutable raw inputs:** Original supplied files are stored untouched under `data/raw/` and are never overwritten in place. Working outputs and validation reports are written strictly to `data/output/`.
- **Additional test fixtures:** Because the supplied 24-row dataset contains zero missing or invalid values, extra negative-case inputs (`T02` and `T03`) will be created as clearly labeled synthetic fixtures under `data/synthetic_tests/`.

## 2. Repository Workflow and Branch Protection

- **Branch model:** Work happens on `feature/*` branches created from `develop`, integrates into `develop`, moves to a `release/*` branch for final review, and lands on `main` only through pull requests.
- **Protected `main` ruleset (`protect-main`):** Configured as **Active** targeting the default branch (`main`) with the following controls:
  - **Restrict deletions:** Enabled to prevent deleting `main`.
  - **Block force pushes:** Enabled to prevent rewriting `main` history.
  - **Require a pull request before merging:** Enabled so changes cannot be pushed directly to `main`.
  - **Bypass list:** Left empty, meaning deletion and force-push blocks apply to all actors (including the repository owner) while the ruleset is active.
- **Single-author PR limitation:** **Required approvals** is set to `0` because GitHub prevents a repository owner from approving their own pull request on a solo project. Automated CI status checks (added in Phase 3) will act as the enforced merge gate instead of human peer approval.

## 3. Baseline Schema and Field Definitions

Observed baseline inputs (`data/raw/practice-data.csv` and `data/raw/mock-input.json`) contain 24 matching records across 5 fields with zero missing values. Per `data/raw/data-dictionary.csv`, field names and units are preserved as supplied:

| Field | Data Type / Format | Unit / Meaning | Baseline Observed Values |
| --- | --- | --- | --- |
| `run_id` | String (text) | Synthetic identifier; preserved strictly as text | `RUN-0001` to `RUN-0024` (unique) |
| `stage` | Categorical string | Pipeline stage (fictional practice value) | `received`, `processing`, `shipped`, `complete` |
| `status` | Categorical string | Record status (fictional practice value) | `open`, `pending`, `closed` |
| `duration_seconds` | Numeric (integer/float) | Execution duration in seconds | Range `6` to `94` seconds (mean `58.25`, median `52.00`, std `24.99`) |
| `version` | String (label) | Pipeline/schema version label | `Version 1` to `Version 5` |

## 4. Documented Validation Rules and Missing-Value Policy

Because `data-dictionary.csv` intentionally leaves strict domain constraints open beyond preserving `run_id` as text, the following enforceable rules are adopted for the validator:

- **No silent mutation:** Missing, blank, or malformed values are never silently dropped, filled with defaults, coerced to zero, or replaced. Every issue is flagged explicitly with its row index, `run_id` (if available), field name, and failure reason.
- **Required columns:** All 5 schema fields (`run_id`, `stage`, `status`, `duration_seconds`, `version`) must exist with exact names; missing columns or completely empty input files fail validation.
- **`run_id` constraint:** Non-empty string matching `^RUN-\d{4}$`, unique across the dataset, preserved as text (never converted to an integer).
- **`stage` constraint:** Must belong to the documented set `{"received", "processing", "shipped", "complete"}`.
- **`status` constraint:** Must belong to the documented set `{"open", "pending", "closed"}`.
- **`duration_seconds` constraint:** Must parse as a valid number and be greater than or equal to `0` (negative durations violate physical elapsed time and fail validation).
- **`version` constraint:** Non-empty string matching `^Version [1-9]\d*$`.
- **CSV / JSON parity:** When both `practice-data.csv` and `mock-input.json` are checked against the same baseline, record counts and field values are expected to match.

## 5. Planned Validation Cases

Recorded in `docs/validation-template.csv` once executed (no test is marked passed prior to capturing real console logs and output artifacts):

- **T01 — Normal input:** Run unmodified `data/raw/practice-data.csv` (24 valid records) and verify clean pass with exit code `0`.
- **T02 — Missing or empty input:** Run a synthetic fixture with an empty file or missing required field values and verify explicit failure reporting with zero silent imputation and a non-zero exit code.
- **T03 — Constraint violation:** Run a synthetic fixture deliberately breaking documented constraints (for example, negative `duration_seconds` and an invalid `status` value) and verify rejection with a non-zero exit code.

## 6. Known Limitations

- The repository models a **simulated local/sandbox pipeline**; it does not connect to production CI/CD targets, cloud accounts, or live deployment infrastructure.
- Solo-repository ownership prevents independent peer code review approvals; pull request checks rely on automated validation rather than a second human reviewer.
- Field domains (`stage`, `status`, `version`) are inferred from the supplied synthetic baseline and `data-dictionary.csv` rather than a production API contract.