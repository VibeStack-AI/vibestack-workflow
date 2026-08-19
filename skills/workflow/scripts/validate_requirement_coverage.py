#!/usr/bin/env python3
"""Validate plan source IDs against issue CSV row traceability."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from plan_utils import read_csv_records
from validate_issues_csv import REQUIRED_COLUMNS, validate_issues_csv

PLAN_REQUIREMENT_RE = re.compile(r"^\s*-\s+`(?P<id>R\d+)`:\s*(?P<value>.*)$", re.MULTILINE)
PLAN_FIGMA_RE = re.compile(r"^\s*-\s+`(?P<id>F\d+)`\s+source node:\s*(?P<value>.*)$", re.MULTILINE)
CSV_REQUIREMENT_RE = re.compile(r"\bRequirements:\s*(?P<ids>R\d+(?:\|R\d+)*)\b")
CSV_FIGMA_RE = re.compile(r"\bFigma:\s*(?P<ids>none|F\d+(?:\|F\d+)*)\b")
INACTIVE_MARKERS = ("n/a", "none", "out of scope", "blocked", "awaiting confirmation")


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def is_active_source(value: str) -> bool:
    clean = value.strip().lower().rstrip(".")
    if not clean:
        return False
    return not any(marker == clean or clean.startswith(marker + ":") for marker in INACTIVE_MARKERS)


def split_ids(value: str) -> set[str]:
    return {item.strip() for item in value.split("|") if item.strip() and item.strip() != "none"}


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    return read_csv_records(path, REQUIRED_COLUMNS)


def extract_plan_sources(plan_text: str) -> tuple[dict[str, str], dict[str, str]]:
    requirements = {
        match.group("id"): match.group("value").strip()
        for match in PLAN_REQUIREMENT_RE.finditer(plan_text)
        if is_active_source(match.group("value"))
    }
    figma_sources = {
        match.group("id"): match.group("value").strip()
        for match in PLAN_FIGMA_RE.finditer(plan_text)
        if is_active_source(match.group("value"))
    }
    return requirements, figma_sources


def extract_csv_sources(rows: list[dict[str, str]]) -> tuple[dict[str, set[str]], dict[str, set[str]], list[str]]:
    requirements_by_row: dict[str, set[str]] = {}
    figma_by_row: dict[str, set[str]] = {}
    errors: list[str] = []

    for row in rows:
        row_id = row["ID"].strip()
        notes = row["Notes"].strip()
        requirement_match = CSV_REQUIREMENT_RE.search(notes)
        figma_match = CSV_FIGMA_RE.search(notes)
        if not requirement_match:
            errors.append(f"{row_id}: Notes is missing Requirements traceability")
            requirements_by_row[row_id] = set()
        else:
            requirements_by_row[row_id] = split_ids(requirement_match.group("ids"))
        if not figma_match:
            errors.append(f"{row_id}: Notes is missing Figma traceability")
            figma_by_row[row_id] = set()
        else:
            figma_by_row[row_id] = split_ids(figma_match.group("ids"))

    return requirements_by_row, figma_by_row, errors


def invert(mapping: dict[str, set[str]]) -> dict[str, list[str]]:
    inverted: dict[str, list[str]] = {}
    for row_id, ids in mapping.items():
        for source_id in ids:
            inverted.setdefault(source_id, []).append(row_id)
    return inverted


def validate_coverage(plan_path: Path, issue_csv_path: Path) -> tuple[list[str], dict]:
    errors = validate_issues_csv(issue_csv_path)
    if errors:
        return [f"invalid issue CSV: {error}" for error in errors], {}

    plan_text = plan_path.read_text(encoding="utf-8")
    plan_requirements, plan_figma = extract_plan_sources(plan_text)
    rows = read_csv_rows(issue_csv_path)
    csv_requirements, csv_figma, trace_errors = extract_csv_sources(rows)

    requirement_rows = invert(csv_requirements)
    figma_rows = invert(csv_figma)
    coverage_errors = list(trace_errors)

    for requirement_id in sorted(plan_requirements):
        if requirement_id not in requirement_rows:
            coverage_errors.append(f"{requirement_id}: plan requirement is not covered by any issue row")
    for figma_id in sorted(plan_figma):
        if figma_id not in figma_rows:
            coverage_errors.append(f"{figma_id}: plan Figma source is not covered by any issue row")

    for requirement_id, row_ids in sorted(requirement_rows.items()):
        if requirement_id not in plan_requirements:
            coverage_errors.append(
                f"{requirement_id}: issue rows {','.join(row_ids)} reference a requirement missing from the plan"
            )
    for figma_id, row_ids in sorted(figma_rows.items()):
        if figma_id not in plan_figma:
            coverage_errors.append(f"{figma_id}: issue rows {','.join(row_ids)} reference a Figma source missing from the plan")

    details = {
        "plan_requirements": plan_requirements,
        "plan_figma_sources": plan_figma,
        "requirement_rows": requirement_rows,
        "figma_rows": figma_rows,
    }
    return coverage_errors, details


def print_text(details: dict) -> None:
    print("Requirement coverage")
    requirements = details.get("plan_requirements", {})
    requirement_rows = details.get("requirement_rows", {})
    if requirements:
        for requirement_id in sorted(requirements):
            rows = ", ".join(requirement_rows.get(requirement_id, [])) or "none"
            print(f"- {requirement_id}: {rows}")
    else:
        print("- no active plan requirements found")

    figma_sources = details.get("plan_figma_sources", {})
    figma_rows = details.get("figma_rows", {})
    print()
    print("Figma coverage")
    if figma_sources:
        for figma_id in sorted(figma_sources):
            rows = ", ".join(figma_rows.get(figma_id, [])) or "none"
            print(f"- {figma_id}: {rows}")
    else:
        print("- no active Figma sources found")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate plan R#/F# source coverage in an issue CSV.")
    parser.add_argument("--plan", required=True, help="Filled workflow plan markdown file.")
    parser.add_argument("--issues", required=True, help="Issue CSV file.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    plan_path = Path(args.plan)
    issue_csv_path = Path(args.issues)
    if not plan_path.exists():
        return fail(f"plan not found: {plan_path}")
    if not issue_csv_path.exists():
        return fail(f"issue CSV not found: {issue_csv_path}")

    try:
        errors, details = validate_coverage(plan_path, issue_csv_path)
    except ValueError as exc:
        return fail(str(exc))

    if args.json:
        print(json.dumps({"errors": errors, **details}, indent=2))
    elif errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
    else:
        print_text(details)
        print()
        print("Requirement coverage validation passed")

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
