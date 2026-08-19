#!/usr/bin/env python3
"""Validate concrete worker evidence for completed delegated issue rows."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from plan_utils import parse_notes_fields, read_csv_records_from_text
from validate_issues_csv import REQUIRED_COLUMNS, validate_issues_csv, validate_issues_csv_content

CONCRETE_WORKER_KEYS = (
    "worker name=",
    "files inspected=",
    "commands run=",
    "results=",
    "residual risk=",
)
PLACEHOLDER_EVIDENCE = {
    "none",
    "required",
    "required when delegated",
    "required when delegated otherwise none",
    "n/a",
}


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def read_csv_rows(content: str) -> list[dict[str, str]]:
    return read_csv_records_from_text(content, REQUIRED_COLUMNS)


def is_worker_delegated(notes: dict[str, str]) -> bool:
    return "worker:" in notes.get("Delegation", "").lower()


def row_has_progress(row: dict[str, str]) -> bool:
    return any(row[field].strip() != "TODO" for field in ("Dev_Status", "Review1_Status", "Regression_Status"))


def row_is_complete(row: dict[str, str]) -> bool:
    return any(row[field].strip() == "DONE" for field in ("Dev_Status", "Review1_Status", "Regression_Status"))


def concrete_worker_evidence(value: str) -> bool:
    lower = value.strip().lower()
    if lower in PLACEHOLDER_EVIDENCE:
        return False
    return all(key in lower for key in CONCRETE_WORKER_KEYS)


def validate_worker_evidence_rows(rows: list[dict[str, str]]) -> list[str]:
    errors: list[str] = []
    for index, row in enumerate(rows, start=2):
        notes = parse_notes_fields(row.get("Notes", ""))
        if not is_worker_delegated(notes):
            continue
        evidence = notes.get("Worker evidence", "")
        if row_has_progress(row) and not evidence:
            errors.append(f"row {index} {row['ID']}: delegated row with progress must include Worker evidence")
            continue
        if row_has_progress(row) and evidence.strip().lower() in PLACEHOLDER_EVIDENCE:
            errors.append(f"row {index} {row['ID']}: delegated row with progress must replace placeholder Worker evidence")
        if row_is_complete(row) and not concrete_worker_evidence(evidence):
            errors.append(
                f"row {index} {row['ID']}: completed delegated row must include concrete Worker evidence "
                "with worker name=, files inspected=, commands run=, results=, and residual risk="
            )
    return errors


def validate_worker_evidence_content(content: str) -> list[str]:
    base_errors = validate_issues_csv_content(content)
    if base_errors:
        return [f"invalid issue CSV: {error}" for error in base_errors]
    try:
        rows = read_csv_rows(content)
    except ValueError as exc:
        return [str(exc)]
    return validate_worker_evidence_rows(rows)


def validate_worker_evidence(path: Path) -> list[str]:
    base_errors = validate_issues_csv(path)
    if base_errors:
        return [f"invalid issue CSV: {error}" for error in base_errors]
    return validate_worker_evidence_content(path.read_text(encoding="utf-8"))


def delegated_row_count(path: Path) -> int:
    try:
        rows = read_csv_rows(path.read_text(encoding="utf-8"))
    except ValueError:
        return 0
    return sum(1 for row in rows if is_worker_delegated(parse_notes_fields(row.get("Notes", ""))))


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate worker evidence for completed delegated issue rows.")
    parser.add_argument("issue_csv", help="Path to the issue CSV file.")
    args = parser.parse_args()

    errors = validate_worker_evidence(Path(args.issue_csv))
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"worker evidence validation passed: {delegated_row_count(Path(args.issue_csv))} delegated rows checked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
