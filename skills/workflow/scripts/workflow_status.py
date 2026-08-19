#!/usr/bin/env python3
"""Report and optionally enforce issue CSV workflow completion state."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from plan_utils import events_path_for, get_issues_dir, last_transitions_by_row, read_csv_records, read_events
from validate_issues_csv import REQUIRED_COLUMNS, STATUS_FIELDS, validate_issues_csv
from validate_requirement_coverage import validate_coverage


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def read_rows(path: Path) -> list[dict[str, str]]:
    return read_csv_records(path, REQUIRED_COLUMNS)


def split_dependencies(value: str) -> list[str]:
    if value.strip() == "none":
        return []
    return [item.strip() for item in value.split("|") if item.strip()]


def latest_issue_csv() -> Path | None:
    issues_dir = get_issues_dir()
    if not issues_dir.exists():
        return None
    files = sorted(issues_dir.glob("*.csv"))
    return files[-1] if files else None


def build_status(path: Path, plan_path: Path | None) -> tuple[list[str], dict]:
    validation_errors = validate_issues_csv(path)
    if validation_errors:
        return [f"invalid issue CSV: {error}" for error in validation_errors], {}

    rows = read_rows(path)
    rows_by_id = {row["ID"].strip(): row for row in rows}
    counts = {field: {"TODO": 0, "DOING": 0, "DONE": 0} for field in sorted(STATUS_FIELDS)}
    active_rows: list[str] = []
    blocked_rows: list[dict[str, object]] = []
    eligible_rows: list[str] = []
    incomplete_rows: list[str] = []

    for row in rows:
        row_id = row["ID"].strip()
        for field in STATUS_FIELDS:
            counts[field][row[field].strip()] += 1
        if any(row[field].strip() == "DOING" for field in STATUS_FIELDS):
            active_rows.append(row_id)
        if any(row[field].strip() != "DONE" for field in STATUS_FIELDS):
            incomplete_rows.append(row_id)

        dependencies = split_dependencies(row["Dependencies"])
        missing = [
            dependency
            for dependency in dependencies
            if dependency not in rows_by_id or rows_by_id[dependency]["Dev_Status"].strip() != "DONE"
        ]
        if row["Dev_Status"].strip() == "TODO":
            if missing:
                blocked_rows.append({"id": row_id, "dependencies": missing})
            else:
                eligible_rows.append(row_id)

    coverage_errors: list[str] = []
    if plan_path:
        coverage_errors, _ = validate_coverage(plan_path, path)

    events = read_events(events_path_for(path))
    last_transitions = {
        row_id: {
            "field": event.get("field", ""),
            "to": event.get("to", ""),
            "ts": event.get("ts", ""),
            "actor": event.get("actor", ""),
        }
        for row_id, event in last_transitions_by_row(events).items()
    }

    complete = not incomplete_rows and not coverage_errors
    details = {
        "issue_csv": str(path),
        "plan": str(plan_path) if plan_path else None,
        "row_count": len(rows),
        "counts": counts,
        "active_rows": active_rows,
        "blocked_rows": blocked_rows,
        "eligible_rows": eligible_rows,
        "incomplete_rows": incomplete_rows,
        "coverage_errors": coverage_errors,
        "complete": complete,
        "event_count": len(events),
        "last_transitions": last_transitions,
    }
    return [], details


def print_text(details: dict) -> None:
    print("Workflow status")
    print(f"- issue CSV: {details['issue_csv']}")
    if details.get("plan"):
        print(f"- plan: {details['plan']}")
    print(f"- rows: {details['row_count']}")
    print(f"- complete: {'yes' if details['complete'] else 'no'}")
    print(f"- active rows: {', '.join(details['active_rows']) or 'none'}")
    last_transitions = details.get("last_transitions") or {}
    for row_id in details["active_rows"]:
        last = last_transitions.get(row_id)
        if last:
            print(
                f"  - {row_id}: last transition {last.get('field')}={last.get('to')} "
                f"at {last.get('ts') or 'unknown'} by {last.get('actor') or 'unknown'}"
            )
    print(f"- eligible TODO rows: {', '.join(details['eligible_rows']) or 'none'}")
    if details["blocked_rows"]:
        blocked = [f"{item['id']} waiting on {'|'.join(item['dependencies'])}" for item in details["blocked_rows"]]
        print(f"- blocked rows: {', '.join(blocked)}")
    else:
        print("- blocked rows: none")
    print(f"- incomplete rows: {', '.join(details['incomplete_rows']) or 'none'}")
    if details["coverage_errors"]:
        print("- coverage errors:")
        for error in details["coverage_errors"]:
            print(f"  - {error}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Report issue CSV workflow completion status.")
    parser.add_argument("--issues", help="Issue CSV file. Omit with --latest to inspect the newest local issue CSV.")
    parser.add_argument("--plan", help="Optional plan file for requirement coverage checks.")
    parser.add_argument("--latest", action="store_true", help="Use the newest issue CSV under ./issues.")
    parser.add_argument("--require-complete", action="store_true", help="Exit non-zero unless every row is complete.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    if args.latest:
        path = latest_issue_csv()
        if path is None:
            return fail("no issue CSV files found under ./issues")
    elif args.issues:
        path = Path(args.issues)
    else:
        return fail("provide --issues or --latest")

    plan_path = Path(args.plan) if args.plan else None
    if not path.exists():
        return fail(f"issue CSV not found: {path}")
    if plan_path and not plan_path.exists():
        return fail(f"plan not found: {plan_path}")

    try:
        errors, details = build_status(path, plan_path)
    except ValueError as exc:
        return fail(str(exc))

    if args.json:
        print(json.dumps({"errors": errors, **details}, indent=2))
    elif errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
    else:
        print_text(details)

    if errors:
        return 1
    if args.require_complete and not details["complete"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
