#!/usr/bin/env python3
"""Migrate local v1 workflow plan and issue CSV files to schema 2."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from enrich_issues_csv import infer_contract_domains
from plan_utils import (
    CURRENT_WORKFLOW_SCHEMA,
    atomic_write_text,
    file_lock,
    get_issues_dir,
    get_plans_dir,
    parse_notes_structured,
    read_csv_records,
    serialize_notes_fields,
    write_csv_text,
)
from validate_issues_csv import REQUIRED_COLUMNS, validate_issues_csv_content

SCHEMA_LINE = f'workflow_schema: "{CURRENT_WORKFLOW_SCHEMA}"'


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def plan_needs_schema(text: str) -> bool:
    if not text.startswith("---\n"):
        return False
    parts = text.split("---\n", 2)
    if len(parts) != 3:
        return False
    return "workflow_schema:" not in parts[1]


def add_schema_to_plan(text: str) -> str:
    parts = text.split("---\n", 2)
    frontmatter = parts[1].rstrip("\n")
    return f"---\n{frontmatter}\n{SCHEMA_LINE}\n---\n{parts[2]}"


def migrate_csv_rows(rows: list[dict[str, str]]) -> int:
    changed = 0
    for row in rows:
        values, trailing = parse_notes_structured(row["Notes"].strip())
        if "Contract domains" in values:
            continue
        values["Contract domains"] = infer_contract_domains(row)
        row["Notes"] = serialize_notes_fields(values, trailing)
        changed += 1
    return changed


def find_pairs() -> list[tuple[Path, Path | None]]:
    plans_dir = get_plans_dir()
    issues_dir = get_issues_dir()
    if not plans_dir.exists():
        return []
    issue_by_stem = {path.stem: path for path in issues_dir.glob("*.csv")} if issues_dir.exists() else {}
    return [(plan_path, issue_by_stem.get(plan_path.stem)) for plan_path in sorted(plans_dir.glob("*.md"))]


def migrate_pair(plan_path: Path, issue_path: Path | None, *, execute: bool) -> list[str]:
    actions: list[str] = []
    plan_text = plan_path.read_text(encoding="utf-8")
    if plan_needs_schema(plan_text):
        actions.append(f"add {SCHEMA_LINE} to {plan_path}")
        if execute:
            atomic_write_text(plan_path, add_schema_to_plan(plan_text))

    if issue_path and issue_path.exists():
        rows = read_csv_records(issue_path, REQUIRED_COLUMNS)
        changed = migrate_csv_rows(rows)
        if changed:
            actions.append(f"add Contract domains to {changed} row(s) in {issue_path}")
            if execute:
                updated = write_csv_text(rows, REQUIRED_COLUMNS)
                errors = validate_issues_csv_content(updated)
                if errors:
                    raise ValueError(
                        f"migrated CSV would be invalid ({issue_path}): " + "; ".join(errors)
                    )
                with file_lock(issue_path):
                    atomic_write_text(issue_path, updated)
    return actions


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate local v1 workflow files to the current schema.")
    parser.add_argument("--plan", help="Migrate one plan file instead of scanning ./plan.")
    parser.add_argument("--issues", help="Issue CSV paired with --plan.")
    parser.add_argument("--execute", action="store_true", help="Write changes. Default is dry-run.")
    args = parser.parse_args()

    if args.issues and not args.plan:
        return fail("--issues requires --plan")

    if args.plan:
        plan_path = Path(args.plan)
        if not plan_path.exists():
            return fail(f"plan not found: {plan_path}")
        issue_path = Path(args.issues) if args.issues else None
        if issue_path and not issue_path.exists():
            return fail(f"issue CSV not found: {issue_path}")
        pairs = [(plan_path, issue_path)]
    else:
        pairs = find_pairs()

    print("Workflow migration")
    print(f"- mode: {'execute' if args.execute else 'dry-run'}")
    print(f"- target schema: {CURRENT_WORKFLOW_SCHEMA}")
    total_actions = 0
    try:
        for plan_path, issue_path in pairs:
            actions = migrate_pair(plan_path, issue_path, execute=args.execute)
            for action in actions:
                print(f"- {action}")
            total_actions += len(actions)
    except (TimeoutError, ValueError) as exc:
        return fail(str(exc))
    if total_actions == 0:
        print("- nothing to migrate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
