#!/usr/bin/env python3
"""Explain current workflow state and recommend the next action."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from plan_delegation import build_parallel_groups, classify_row, read_rows as read_issue_rows
from plan_quality_lint import lint_plan
from plan_utils import get_issues_dir, get_plans_dir, lock_is_stale
from validate_issue_readiness import validate_issue_readiness
from validate_issues_csv import validate_issues_csv
from validate_plan import validate_plan_content
from validate_requirement_coverage import validate_coverage
from validate_worker_evidence import validate_worker_evidence
from workflow_status import build_status, latest_issue_csv


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def command_parts(command: list[str]) -> str:
    return " ".join(command)


def python_command(*parts: str) -> str:
    """Suggest commands using the interpreter this project actually uses."""
    from profile import load_profile

    return command_parts([load_profile().python_executable(), *parts])


def plan_validation_errors(plan_path: Path | None) -> list[str]:
    if not plan_path:
        return []
    if not plan_path.exists():
        return [f"plan not found: {plan_path}"]
    content = plan_path.read_text(encoding="utf-8")
    errors = validate_plan_content(content)
    errors.extend(lint_plan(plan_path))
    return errors


def issue_validation_errors(issue_path: Path | None) -> list[str]:
    if not issue_path:
        return []
    errors = validate_issues_csv(issue_path)
    if not errors:
        errors.extend(validate_issue_readiness(issue_path))
        errors.extend(validate_worker_evidence(issue_path))
    return errors


def delegation_summary(issue_path: Path) -> dict:
    try:
        rows = read_issue_rows(issue_path)
    except ValueError:
        return {"rows": [], "parallel_groups": [], "parallel_batches": []}
    rows_by_id = {row["ID"].strip(): row for row in rows}
    classifications = [classify_row(row, rows_by_id) for row in rows]
    groups = build_parallel_groups(classifications, rows_by_id)
    return {
        "rows": classifications,
        "parallel_groups": groups,
        "parallel_batches": groups,
    }


def recommend_next_action(
    plan_path: Path | None,
    issue_path: Path | None,
    status: dict,
    errors: dict,
    delegation: dict,
) -> str:
    if errors["plan"]:
        return (
            python_command('".codex/skills/vibestack-workflow/scripts/validate_plan.py"', f'"{plan_path}"')
            + " && "
            + python_command('".codex/skills/vibestack-workflow/scripts/plan_quality_lint.py"', f'"{plan_path}"')
        )
    if not issue_path:
        return python_command(
            '".codex/skills/vibestack-workflow/scripts/create_issues_csv.py"',
            "--plan",
            f'"{plan_path}"' if plan_path else '"plan/<timestamp>-<slug>.md"',
            "--scope",
            "<scope>",
        )
    if errors["issues"]:
        return python_command('".codex/skills/vibestack-workflow/scripts/validate_issues_csv.py"', f'"{issue_path}"')
    if errors["coverage"]:
        return python_command(
            '".codex/skills/vibestack-workflow/scripts/validate_requirement_coverage.py"',
            "--plan",
            f'"{plan_path}"',
            "--issues",
            f'"{issue_path}"',
        )
    active_rows = status.get("active_rows") or []
    if active_rows:
        last = (status.get("last_transitions") or {}).get(active_rows[0]) or {}
        started = ""
        if last.get("ts"):
            started = f" (last transition {last.get('field')}={last.get('to')} at {last['ts']} by {last.get('actor') or 'unknown'})"
        return f"Finish active row {active_rows[0]}{started}, run its Test_Method, then update the CSV status."
    eligible_rows = status.get("eligible_rows") or []
    if eligible_rows:
        parallel_groups = delegation.get("parallel_groups") or []
        first_parallel_group = next((group for group in parallel_groups if len(group) > 1), None)
        if first_parallel_group:
            return python_command(
                '".codex/skills/vibestack-workflow/scripts/update_issues_csv.py"',
                f'"{issue_path}"',
                "--start-parallel",
                '"' + "|".join(first_parallel_group) + '"',
            )
        return python_command(
            '".codex/skills/vibestack-workflow/scripts/update_issues_csv.py"',
            f'"{issue_path}"',
            "--id",
            eligible_rows[0],
            "--field",
            "Dev_Status",
            "--status",
            "DOING",
        )
    incomplete_rows = status.get("incomplete_rows") or []
    if incomplete_rows:
        return "Resolve blocked dependencies before continuing the next issue row."
    return python_command(
        '".codex/skills/vibestack-workflow/scripts/workflow_report.py"',
        "--plan",
        f'"{plan_path}"',
        "--issues",
        f'"{issue_path}"',
        "--require-complete",
    )


def build_heal_report(*, execute: bool) -> dict:
    """Inspect local workflow state for recoverable problems; optionally clean stale locks."""
    lock_reports: list[dict] = []
    removed: list[str] = []
    for directory in (get_plans_dir(), get_issues_dir()):
        if not directory.exists():
            continue
        for lock_path in sorted(directory.rglob("*.lock")):
            stale = lock_is_stale(lock_path)
            entry = {"path": str(lock_path), "stale": stale, "removed": False}
            if stale and execute:
                try:
                    lock_path.unlink()
                    entry["removed"] = True
                    removed.append(str(lock_path))
                except FileNotFoundError:
                    entry["removed"] = True
            lock_reports.append(entry)

    issues_dir = get_issues_dir()
    plans_dir = get_plans_dir()
    plan_stems = {path.stem for path in plans_dir.glob("*.md")} if plans_dir.exists() else set()
    orphan_issues = (
        [str(path) for path in sorted(issues_dir.glob("*.csv")) if path.stem not in plan_stems]
        if issues_dir.exists()
        else []
    )
    return {
        "locks": lock_reports,
        "removed_locks": removed,
        "orphan_issues": orphan_issues,
        "execute": execute,
    }


def print_heal(report: dict) -> None:
    print("Workflow heal")
    print(f"- mode: {'execute' if report.get('execute') else 'dry-run'}")
    locks = report.get("locks") or []
    if not locks:
        print("- lock files: none")
    for entry in locks:
        marker = "removed" if entry.get("removed") else ("stale" if entry.get("stale") else "active")
        print(f"- lock file: {entry['path']} ({marker})")
    orphans = report.get("orphan_issues") or []
    if orphans:
        print("- orphan issue CSVs (archive with workflow_archive.py --include-incomplete):")
        for path in orphans:
            print(f"  - {path}")
    else:
        print("- orphan issue CSVs: none")


def build_doctor_report(plan_path: Path | None, issue_path: Path | None) -> dict:
    plan_errors = plan_validation_errors(plan_path)
    issue_errors = issue_validation_errors(issue_path)
    coverage_errors: list[str] = []
    status_errors: list[str] = []
    status: dict = {}

    if plan_path and issue_path and not issue_errors:
        coverage_errors, _ = validate_coverage(plan_path, issue_path)
        status_errors, status = build_status(issue_path, plan_path)
    elif issue_path and not issue_errors:
        status_errors, status = build_status(issue_path, None)

    errors = {
        "plan": plan_errors,
        "issues": issue_errors,
        "coverage": coverage_errors,
        "status": status_errors,
    }
    delegation = delegation_summary(issue_path) if issue_path and not issue_errors else {"rows": [], "parallel_groups": [], "parallel_batches": []}
    report = {
        "plan": str(plan_path) if plan_path else None,
        "issue_csv": str(issue_path) if issue_path else None,
        "errors": errors,
        "status": status,
        "delegation": delegation,
    }
    report["next_action"] = recommend_next_action(plan_path, issue_path, status, errors, delegation)
    report["has_blockers"] = any(errors.values())
    return report


def print_text(report: dict) -> None:
    print("Workflow doctor")
    print(f"- plan: {report.get('plan') or 'none'}")
    print(f"- issue CSV: {report.get('issue_csv') or 'none'}")
    status = report.get("status") or {}
    if status:
        print(f"- complete: {'yes' if status.get('complete') else 'no'}")
        print(f"- active rows: {', '.join(status.get('active_rows') or []) or 'none'}")
        print(f"- eligible rows: {', '.join(status.get('eligible_rows') or []) or 'none'}")
        print(f"- incomplete rows: {', '.join(status.get('incomplete_rows') or []) or 'none'}")
    for group, errors in (report.get("errors") or {}).items():
        if not errors:
            continue
        print(f"- {group} blockers:")
        for error in errors:
            print(f"  - {error}")
    groups = (report.get("delegation") or {}).get("parallel_groups") or []
    print(f"- parallel worker groups: {', '.join('|'.join(group) for group in groups) or 'none'}")
    print(f"- next action: {report.get('next_action')}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnose workflow state and recommend the next action.")
    parser.add_argument("--plan", help="Filled workflow plan markdown file.")
    parser.add_argument("--issues", help="Issue CSV file.")
    parser.add_argument("--latest", action="store_true", help="Use the newest issue CSV under ./issues when --issues is omitted.")
    parser.add_argument("--heal", action="store_true", help="Report stale locks and orphan issue CSVs; dry-run by default.")
    parser.add_argument("--execute", action="store_true", help="With --heal, remove verified-stale lock files.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero when blockers are present.")
    args = parser.parse_args()

    if args.heal:
        heal_report = build_heal_report(execute=args.execute)
        if args.json:
            print(json.dumps(heal_report, indent=2))
        else:
            print_heal(heal_report)
        return 0

    issue_path = Path(args.issues) if args.issues else None
    if args.latest and issue_path is None:
        issue_path = latest_issue_csv()
        if issue_path is None:
            return fail("no issue CSV files found under ./issues")
    plan_path = Path(args.plan) if args.plan else None

    report = build_doctor_report(plan_path, issue_path)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_text(report)

    if args.strict and report["has_blockers"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
