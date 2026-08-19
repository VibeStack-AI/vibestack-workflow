#!/usr/bin/env python3
"""Lint issue CSV rows for execution readiness beyond schema validity."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from plan_utils import dependency_cycles_from_rows, read_csv_records_from_text, split_pipe, text_has_token
from validate_issues_csv import REQUIRED_COLUMNS, validate_issues_csv, validate_issues_csv_content

GENERIC_ACCEPTANCE = {
    "implemented",
    "done",
    "complete",
    "completed",
    "works",
    "validated",
    "passes",
}
BROAD_FILE_VALUES = {
    ".",
    "./",
    "backend",
    "backend/",
    "frontend",
    "frontend/",
    "frontend/src",
    "frontend/src/",
    "frontend-backoffice",
    "frontend-backoffice/",
    "frontend-backoffice/src",
    "frontend-backoffice/src/",
}
REGRESSION_WORDS = ("regression", "completeness", "final", "broad")
REGRESSION_PHRASES = ("workflow validation",)


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def read_csv_rows(content: str) -> list[dict[str, str]]:
    return read_csv_records_from_text(content, REQUIRED_COLUMNS)


def word_count(value: str) -> int:
    return len(re.findall(r"[A-Za-z0-9_./-]+", value))


def is_regression_row(row: dict[str, str]) -> bool:
    text = " ".join([row["Title"], row["Description"], row["Acceptance"], row["Test_Method"]]).lower()
    return any(phrase in text for phrase in REGRESSION_PHRASES) or any(
        text_has_token(text, word) for word in REGRESSION_WORDS
    )


def validate_dependency_cycles(rows: list[dict[str, str]]) -> list[str]:
    return dependency_cycles_from_rows(rows)


def validate_row_readiness(rows: list[dict[str, str]]) -> list[str]:
    errors: list[str] = []
    row_count = len(rows)

    for index, row in enumerate(rows, start=2):
        issue_id = row["ID"].strip()
        acceptance = row["Acceptance"].strip()
        test_method = row["Test_Method"].strip()
        files = row["Files"].strip()
        clean_acceptance = acceptance.lower().rstrip(".")

        if clean_acceptance in GENERIC_ACCEPTANCE or word_count(acceptance) < 6:
            errors.append(f"row {index} {issue_id}: Acceptance must be concrete enough for pass/fail review")

        if test_method.lower().startswith("manual:") and word_count(test_method.split(":", 1)[1]) < 4:
            errors.append(f"row {index} {issue_id}: manual Test_Method must include repeatable steps or evidence")
        if test_method.lower() in {"manual", "none"}:
            errors.append(f"row {index} {issue_id}: Test_Method must name a command or repeatable manual steps")

        if files == "TBD":
            errors.append(f"row {index} {issue_id}: Files must be narrowed before execution")
        if not is_regression_row(row):
            broad_parts = [part for part in split_pipe(files) if part in BROAD_FILE_VALUES]
            if broad_parts:
                errors.append(
                    f"row {index} {issue_id}: non-regression row Files is too broad for execution: {'|'.join(broad_parts)}"
                )

        if row_count > 1 and is_regression_row(row) and row["Dependencies"].strip() == "none":
            errors.append(f"row {index} {issue_id}: regression or completeness row should depend on implementation rows")

    errors.extend(validate_dependency_cycles(rows))
    return errors


def validate_issue_readiness_content(content: str) -> list[str]:
    base_errors = validate_issues_csv_content(content)
    if base_errors:
        return [f"invalid issue CSV: {error}" for error in base_errors]
    try:
        rows = read_csv_rows(content)
    except ValueError as exc:
        return [str(exc)]
    return validate_row_readiness(rows)


def validate_issue_readiness(path: Path) -> list[str]:
    base_errors = validate_issues_csv(path)
    if base_errors:
        return [f"invalid issue CSV: {error}" for error in base_errors]
    return validate_issue_readiness_content(path.read_text(encoding="utf-8"))


def issue_row_count(path: Path) -> int:
    try:
        return len(read_csv_rows(path.read_text(encoding="utf-8")))
    except ValueError:
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint issue CSV rows for execution readiness.")
    parser.add_argument("issue_csv", help="Path to the issue CSV file.")
    args = parser.parse_args()

    errors = validate_issue_readiness(Path(args.issue_csv))
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"issue readiness validation passed: {issue_row_count(Path(args.issue_csv))} rows checked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
