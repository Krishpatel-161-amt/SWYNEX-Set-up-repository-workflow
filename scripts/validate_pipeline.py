#!/usr/bin/env python3
"""Validate synthetic delivery-pipeline CSV/JSON inputs without mutating them.

Uses only the Python standard library so reviewers can run it with zero
third-party package installs.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REQUIRED_FIELDS: tuple[str, ...] = (
    "run_id",
    "stage",
    "status",
    "duration_seconds",
    "version",
)
ALLOWED_STAGES: frozenset[str] = frozenset(
    {"received", "processing", "shipped", "complete"}
)
ALLOWED_STATUSES: frozenset[str] = frozenset({"open", "pending", "closed"})
RUN_ID_PATTERN: re.Pattern[str] = re.compile(r"^RUN-\d{4}$")
VERSION_PATTERN: re.Pattern[str] = re.compile(r"^Version [1-9]\d*$")


def make_issue(
    row: int | None,
    run_id: str | None,
    field: str | None,
    code: str,
    message: str,
) -> dict[str, Any]:
    return {
        "row": row,
        "run_id": run_id,
        "field": field,
        "code": code,
        "message": message,
    }


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def parse_duration(value: Any) -> tuple[int | float | None, str | None, str | None]:
    """Return (parsed_number, error_code, error_message)."""
    if is_missing(value):
        return None, "MISSING_VALUE", "duration_seconds is missing or blank."
    if isinstance(value, bool):
        return None, "INVALID_TYPE", f"Boolean value {value!r} is not a valid duration."
    if isinstance(value, (int, float)):
        num = value
    elif isinstance(value, str):
        raw = value.strip()
        if value != raw:
            return (
                None,
                "FORMAT_VIOLATION",
                f"duration_seconds has leading/trailing whitespace: {value!r}.",
            )
        try:
            num = int(raw) if re.fullmatch(r"[+-]?\d+", raw) else float(raw)
        except ValueError:
            return (
                None,
                "INVALID_TYPE",
                f"duration_seconds is not numeric: {value!r}.",
            )
    else:
        return (
            None,
            "INVALID_TYPE",
            f"Unsupported type for duration_seconds: {type(value).__name__}.",
        )

    if not math.isfinite(num):
        return None, "CONSTRAINT_VIOLATION", f"duration_seconds must be finite, got {value!r}."
    if num < 0:
        return (
            None,
            "CONSTRAINT_VIOLATION",
            f"duration_seconds must be >= 0 seconds, got {num}.",
        )
    return num, None, None


def load_records(
    input_path: Path,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Load CSV or JSON records read-only without coercing run_id."""
    suffix = input_path.suffix.lower()
    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    if suffix not in {".csv", ".json"}:
        issues.append(
            make_issue(
                None,
                None,
                None,
                "UNSUPPORTED_FORMAT",
                f"Expected .csv or .json input, got {suffix or '<no extension>'}.",
            )
        )
        return suffix.lstrip(".") or "unknown", [], issues, warnings

    raw_text = input_path.read_text(encoding="utf-8-sig")
    if raw_text.strip() == "":
        issues.append(
            make_issue(
                None,
                None,
                None,
                "EMPTY_FILE",
                f"Input file {input_path.as_posix()} is empty.",
            )
        )
        return suffix.lstrip("."), [], issues, warnings

    if suffix == ".csv":
        with input_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fieldnames = reader.fieldnames or []
            if not fieldnames:
                issues.append(
                    make_issue(
                        None,
                        None,
                        None,
                        "EMPTY_HEADER",
                        "CSV file has no header row.",
                    )
                )
                return "csv", [], issues, warnings

            seen_headers: set[str] = set()
            for name in fieldnames:
                if name in seen_headers:
                    issues.append(
                        make_issue(
                            1,
                            None,
                            name,
                            "DUPLICATE_COLUMN",
                            f"Duplicate CSV header column detected: {name!r}.",
                        )
                    )
                seen_headers.add(name)

            missing_cols = [c for c in REQUIRED_FIELDS if c not in fieldnames]
            for col in missing_cols:
                issues.append(
                    make_issue(
                        1,
                        None,
                        col,
                        "MISSING_COLUMN",
                        f"Required column {col!r} is missing from CSV header.",
                    )
                )

            extra_cols = [c for c in fieldnames if c not in REQUIRED_FIELDS]
            for col in extra_cols:
                warnings.append(
                    make_issue(
                        1,
                        None,
                        col,
                        "UNEXPECTED_COLUMN",
                        f"Unexpected extra column {col!r} present in CSV header.",
                    )
                )

            records: list[dict[str, Any]] = []
            for row_idx, row in enumerate(reader, start=2):
                if None in row:
                    issues.append(
                        make_issue(
                            row_idx,
                            row.get("run_id") if isinstance(row.get("run_id"), str) else None,
                            None,
                            "MALFORMED_ROW",
                            f"Row has more fields than header columns: extra={row[None]!r}.",
                        )
                    )
                records.append({k: v for k, v in row.items() if k is not None})

        if not records:
            issues.append(
                make_issue(
                    None,
                    None,
                    None,
                    "EMPTY_DATASET",
                    "CSV contains header row only and 0 data records.",
                )
            )
        return "csv", records, issues, warnings

    # JSON branch
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        issues.append(
            make_issue(
                exc.lineno,
                None,
                None,
                "INVALID_JSON",
                f"Malformed JSON: {exc.msg}.",
            )
        )
        return "json", [], issues, warnings

    if not isinstance(payload, list):
        issues.append(
            make_issue(
                None,
                None,
                None,
                "INVALID_JSON_STRUCTURE",
                f"Expected a JSON array of records, got {type(payload).__name__}.",
            )
        )
        return "json", [], issues, warnings

    if len(payload) == 0:
        issues.append(
            make_issue(
                None,
                None,
                None,
                "EMPTY_DATASET",
                "JSON array contains 0 data records.",
            )
        )
        return "json", [], issues, warnings

    return "json", payload, issues, warnings


def validate_records(
    records: list[dict[str, Any]],
    input_format: str,
) -> tuple[int, int, list[dict[str, Any]], list[dict[str, Any]], list[int | float], list[dict[str, Any]]]:
    """Validate individual records against documented schema and constraints."""
    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    seen_run_ids: dict[str, int] = {}
    valid_durations: list[int | float] = []
    normalized_for_parity: list[dict[str, Any]] = []
    valid_count = 0
    invalid_count = 0

    for idx, record in enumerate(records, start=1):
        row_label = idx + 1 if input_format == "csv" else idx
        row_errors: list[dict[str, Any]] = []

        if not isinstance(record, dict):
            row_errors.append(
                make_issue(
                    row_label,
                    None,
                    None,
                    "INVALID_RECORD",
                    f"Expected record object, got {type(record).__name__}.",
                )
            )
            issues.extend(row_errors)
            invalid_count += 1
            continue

        raw_run_id = record.get("run_id")
        run_id_display = raw_run_id if isinstance(raw_run_id, str) and raw_run_id.strip() else None

        if input_format == "json":
            for req in REQUIRED_FIELDS:
                if req not in record:
                    row_errors.append(
                        make_issue(
                            row_label,
                            run_id_display,
                            req,
                            "MISSING_FIELD",
                            f"Required field {req!r} is missing from JSON object.",
                        )
                    )
            for extra in record:
                if extra not in REQUIRED_FIELDS:
                    warnings.append(
                        make_issue(
                            row_label,
                            run_id_display,
                            extra,
                            "UNEXPECTED_FIELD",
                            f"Unexpected extra field {extra!r} present in JSON object.",
                        )
                    )

        # 1. run_id: required, preserved strictly as text, ^RUN-\d{4}$, unique
        if "run_id" in record:
            if is_missing(raw_run_id):
                row_errors.append(
                    make_issue(
                        row_label,
                        None,
                        "run_id",
                        "MISSING_VALUE",
                        "run_id is missing or blank.",
                    )
                )
            elif not isinstance(raw_run_id, str):
                row_errors.append(
                    make_issue(
                        row_label,
                        str(raw_run_id),
                        "run_id",
                        "INVALID_TYPE",
                        f"run_id must be preserved as text (string), got {type(raw_run_id).__name__}.",
                    )
                )
            elif not RUN_ID_PATTERN.fullmatch(raw_run_id):
                hint = (
                    " (contains leading/trailing whitespace)"
                    if raw_run_id != raw_run_id.strip()
                    else ""
                )
                row_errors.append(
                    make_issue(
                        row_label,
                        raw_run_id,
                        "run_id",
                        "CONSTRAINT_VIOLATION",
                        f"run_id {raw_run_id!r} does not match ^RUN-\\d{{4}}${hint}.",
                    )
                )
            elif raw_run_id in seen_run_ids:
                row_errors.append(
                    make_issue(
                        row_label,
                        raw_run_id,
                        "run_id",
                        "DUPLICATE_RUN_ID",
                        f"Duplicate run_id {raw_run_id!r} (first seen at row {seen_run_ids[raw_run_id]}).",
                    )
                )
            else:
                seen_run_ids[raw_run_id] = row_label

        # 2. stage: required, allowed set
        if "stage" in record:
            raw_stage = record.get("stage")
            if is_missing(raw_stage):
                row_errors.append(
                    make_issue(
                        row_label,
                        run_id_display,
                        "stage",
                        "MISSING_VALUE",
                        "stage is missing or blank.",
                    )
                )
            elif not isinstance(raw_stage, str) or raw_stage not in ALLOWED_STAGES:
                hint = (
                    " (contains leading/trailing whitespace)"
                    if isinstance(raw_stage, str) and raw_stage.strip() in ALLOWED_STAGES
                    else ""
                )
                row_errors.append(
                    make_issue(
                        row_label,
                        run_id_display,
                        "stage",
                        "CONSTRAINT_VIOLATION",
                        f"stage {raw_stage!r} is not in allowed set {sorted(ALLOWED_STAGES)}{hint}.",
                    )
                )

        # 3. status: required, allowed set
        if "status" in record:
            raw_status = record.get("status")
            if is_missing(raw_status):
                row_errors.append(
                    make_issue(
                        row_label,
                        run_id_display,
                        "status",
                        "MISSING_VALUE",
                        "status is missing or blank.",
                    )
                )
            elif not isinstance(raw_status, str) or raw_status not in ALLOWED_STATUSES:
                hint = (
                    " (contains leading/trailing whitespace)"
                    if isinstance(raw_status, str) and raw_status.strip() in ALLOWED_STATUSES
                    else ""
                )
                row_errors.append(
                    make_issue(
                        row_label,
                        run_id_display,
                        "status",
                        "CONSTRAINT_VIOLATION",
                        f"status {raw_status!r} is not in allowed set {sorted(ALLOWED_STATUSES)}{hint}.",
                    )
                )

        # 4. duration_seconds: required, finite number >= 0
        parsed_duration: int | float | None = None
        if "duration_seconds" in record:
            parsed_duration, err_code, err_msg = parse_duration(record.get("duration_seconds"))
            if err_code is not None and err_msg is not None:
                row_errors.append(
                    make_issue(
                        row_label,
                        run_id_display,
                        "duration_seconds",
                        err_code,
                        err_msg,
                    )
                )
            elif parsed_duration is not None:
                valid_durations.append(parsed_duration)

        # 5. version: required, ^Version [1-9]\d*$
        if "version" in record:
            raw_version = record.get("version")
            if is_missing(raw_version):
                row_errors.append(
                    make_issue(
                        row_label,
                        run_id_display,
                        "version",
                        "MISSING_VALUE",
                        "version is missing or blank.",
                    )
                )
            elif not isinstance(raw_version, str) or not VERSION_PATTERN.fullmatch(raw_version):
                hint = (
                    " (contains leading/trailing whitespace)"
                    if isinstance(raw_version, str) and VERSION_PATTERN.fullmatch(raw_version.strip())
                    else ""
                )
                row_errors.append(
                    make_issue(
                        row_label,
                        run_id_display,
                        "version",
                        "CONSTRAINT_VIOLATION",
                        f"version {raw_version!r} does not match ^Version [1-9]\\d*${hint}.",
                    )
                )

        if row_errors:
            issues.extend(row_errors)
            invalid_count += 1
        else:
            valid_count += 1
            normalized_for_parity.append(
                {
                    "run_id": record["run_id"],
                    "stage": record["stage"],
                    "status": record["status"],
                    "duration_seconds": float(parsed_duration) if parsed_duration is not None else None,
                    "version": record["version"],
                }
            )

    return valid_count, invalid_count, issues, warnings, valid_durations, normalized_for_parity


def compute_duration_stats(values: list[int | float]) -> dict[str, float | int] | None:
    if not values:
        return None
    return {
        "count": len(values),
        "min_seconds": round(float(min(values)), 2),
        "max_seconds": round(float(max(values)), 2),
        "mean_seconds": round(float(statistics.mean(values)), 2),
        "median_seconds": round(float(statistics.median(values)), 2),
        "stdev_seconds": round(float(statistics.stdev(values)), 2) if len(values) >= 2 else 0.0,
    }


def check_parity(
    primary_records: list[dict[str, Any]],
    compare_path: Path,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compare normalized valid records against a second baseline file."""
    parity_issues: list[dict[str, Any]] = []
    if not compare_path.exists():
        parity_issues.append(
            make_issue(
                None,
                None,
                None,
                "COMPARE_FILE_NOT_FOUND",
                f"Comparison file not found: {compare_path.as_posix()}.",
            )
        )
        return {"compared_with": compare_path.as_posix(), "matched": False}, parity_issues

    comp_format, comp_records, comp_load_issues, _ = load_records(compare_path)
    if comp_load_issues:
        parity_issues.extend(comp_load_issues)
        return {"compared_with": compare_path.as_posix(), "matched": False}, parity_issues

    _, _, comp_val_issues, _, _, comp_normalized = validate_records(comp_records, comp_format)
    if comp_val_issues:
        parity_issues.append(
            make_issue(
                None,
                None,
                None,
                "COMPARE_VALIDATION_FAILED",
                f"Comparison file {compare_path.as_posix()} failed validation ({len(comp_val_issues)} issue(s)).",
            )
        )
        return {"compared_with": compare_path.as_posix(), "matched": False}, parity_issues

    if len(primary_records) != len(comp_normalized):
        parity_issues.append(
            make_issue(
                None,
                None,
                None,
                "PARITY_MISMATCH",
                f"Record count mismatch: primary={len(primary_records)} vs compare={len(comp_normalized)}.",
            )
        )
        return {
            "compared_with": compare_path.as_posix(),
            "matched": False,
            "primary_count": len(primary_records),
            "compare_count": len(comp_normalized),
        }, parity_issues

    mismatches = 0
    for idx, (rec_a, rec_b) in enumerate(zip(primary_records, comp_normalized), start=1):
        if rec_a != rec_b:
            mismatches += 1
            parity_issues.append(
                make_issue(
                    idx,
                    rec_a.get("run_id"),
                    None,
                    "PARITY_MISMATCH",
                    f"Record {idx} differs: primary={rec_a} vs compare={rec_b}.",
                )
            )

    matched = mismatches == 0
    return {
        "compared_with": compare_path.as_posix(),
        "matched": matched,
        "primary_count": len(primary_records),
        "compare_count": len(comp_normalized),
        "mismatch_count": mismatches,
    }, parity_issues


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate delivery-pipeline CSV/JSON records against documented constraints."
    )
    parser.add_argument("--input", required=True, help="Path to CSV or JSON input file.")
    parser.add_argument(
        "--compare",
        default=None,
        help="Optional second CSV/JSON baseline file to verify exact record parity.",
    )
    parser.add_argument(
        "--report",
        default=None,
        help="Optional path to write a structured JSON validation report.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_path = Path(args.input)

    if not input_path.exists():
        print(f"[FAIL] Input file not found: {input_path.as_posix()}", file=sys.stderr)
        return 2

    input_format, records, load_issues, load_warnings = load_records(input_path)
    all_issues = list(load_issues)
    all_warnings = list(load_warnings)

    valid_count = 0
    invalid_count = 0
    duration_stats = None
    parity_result = None

    has_structural_blocker = any(
        issue["code"] in {"MISSING_COLUMN", "DUPLICATE_COLUMN", "EMPTY_FILE", "EMPTY_HEADER", "EMPTY_DATASET", "INVALID_JSON", "INVALID_JSON_STRUCTURE", "UNSUPPORTED_FORMAT"}
        for issue in load_issues
    )

    normalized_primary: list[dict[str, Any]] = []
    if records and not has_structural_blocker:
        (
            valid_count,
            invalid_count,
            val_issues,
            val_warnings,
            valid_durations,
            normalized_primary,
        ) = validate_records(records, input_format)
        all_issues.extend(val_issues)
        all_warnings.extend(val_warnings)
        duration_stats = compute_duration_stats(valid_durations)

    if args.compare:
        if all_issues:
            parity_result = {
                "compared_with": Path(args.compare).as_posix(),
                "matched": False,
                "skipped_reason": "Primary input failed validation.",
            }
        else:
            parity_result, parity_issues = check_parity(normalized_primary, Path(args.compare))
            all_issues.extend(parity_issues)

    passed = len(all_issues) == 0
    exit_code = 0 if passed else 1
    status = "PASS" if passed else "FAIL"

    report: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input_file": input_path.as_posix(),
        "input_format": input_format,
        "input_mutated": False,
        "status": status,
        "exit_code": exit_code,
        "summary": {
            "total_records": len(records),
            "valid_records": valid_count,
            "invalid_records": invalid_count,
            "error_count": len(all_issues),
            "warning_count": len(all_warnings),
            "duration_seconds_stats": duration_stats,
        },
        "parity_check": parity_result,
        "issues": all_issues,
        "warnings": all_warnings,
    }

    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"[{status}] Input: {input_path.as_posix()} ({input_format.upper()})")
    print(
        f"Records: total={len(records)} | valid={valid_count} | "
        f"invalid={invalid_count} | errors={len(all_issues)} | warnings={len(all_warnings)}"
    )
    if duration_stats:
        print(
            "duration_seconds (valid values): "
            f"min={duration_stats['min_seconds']}s, max={duration_stats['max_seconds']}s, "
            f"mean={duration_stats['mean_seconds']}s, median={duration_stats['median_seconds']}s, "
            f"stdev={duration_stats['stdev_seconds']}s"
        )
    if parity_result is not None:
        print(f"Parity check vs {parity_result['compared_with']}: matched={parity_result['matched']}")
    for warn in all_warnings:
        print(f"  - WARN [row={warn['row']}, field={warn['field']}] {warn['code']}: {warn['message']}")
    for issue in all_issues:
        print(
            f"  - ERROR [row={issue['row']}, run_id={issue['run_id']}, field={issue['field']}] "
            f"{issue['code']}: {issue['message']}"
        )
    if args.report:
        print(f"Report written: {Path(args.report).as_posix()}")
    print(f"Exit code: {exit_code}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())