#!/usr/bin/env python3
"""Build a concise workflow completion report."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from plan_utils import events_path_for, last_transitions_by_row, parse_frontmatter, read_csv_records, read_events
from record_test_evidence import default_evidence_path, read_evidence, summarize_evidence
from validate_issues_csv import REQUIRED_COLUMNS
from validate_plan import label_value, strip_frontmatter
from workflow_status import build_status


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def plan_labels(plan_path: Path) -> dict[str, str]:
    body = strip_frontmatter(plan_path.read_text(encoding="utf-8"))
    labels = [
        "Mode",
        "Pass/fail outcome",
        "User problem",
        "Product value",
        "Success evidence",
        "Focused checks",
        "Broad checks",
        "Skipped checks and concrete blockers",
        "Residual risk",
    ]
    return {label: label_value(body, label) or "" for label in labels}


def done_rows_missing_evidence(
    issue_csv_path: Path,
    evidence_records: list[dict],
    events: list[dict],
) -> list[str]:
    """Dev-DONE rows lacking both a passing evidence record and a manual/skip event."""
    rows = read_csv_records(issue_csv_path, REQUIRED_COLUMNS)
    passing_rows = {
        str(record.get("row", "")).strip()
        for record in evidence_records
        if record.get("exit_code") == 0
    }
    waived_rows = {
        str(event.get("row", "")).strip()
        for event in events
        if event.get("manual_evidence") or event.get("skipped_evidence")
    }
    missing: list[str] = []
    for row in rows:
        row_id = row["ID"].strip()
        if row["Dev_Status"].strip() != "DONE":
            continue
        if row_id not in passing_rows and row_id not in waived_rows:
            missing.append(row_id)
    return missing


def build_report(plan_path: Path, issue_csv_path: Path, evidence_path: Path | None = None) -> tuple[list[str], dict]:
    status_errors, status = build_status(issue_csv_path, plan_path)
    if status_errors:
        return status_errors, {}
    try:
        frontmatter = parse_frontmatter(plan_path)
    except ValueError as exc:
        return [str(exc)], {}
    labels = plan_labels(plan_path)
    if evidence_path is None:
        default_path = default_evidence_path(issue_csv_path, issue_csv_path.parent.parent)
        evidence_path = default_path if default_path.exists() else None
    evidence_summary = {}
    evidence_records: list[dict] = []
    if evidence_path:
        try:
            evidence_records = read_evidence(evidence_path)
        except ValueError as exc:
            return [str(exc)], {}
        evidence_summary = summarize_evidence(evidence_records)

    events = read_events(events_path_for(issue_csv_path))
    last_transitions = last_transitions_by_row(events)
    missing_evidence_rows = done_rows_missing_evidence(issue_csv_path, evidence_records, events)

    report = {
        "plan": str(plan_path),
        "issue_csv": str(issue_csv_path),
        "test_evidence": str(evidence_path) if evidence_path else None,
        "task": frontmatter.get("task", ""),
        "complexity": frontmatter.get("complexity", ""),
        "mode": labels.get("Mode", ""),
        "pass_fail_outcome": labels.get("Pass/fail outcome", ""),
        "user_problem": labels.get("User problem", ""),
        "product_value": labels.get("Product value", ""),
        "success_evidence": labels.get("Success evidence", ""),
        "focused_checks": labels.get("Focused checks", ""),
        "broad_checks": labels.get("Broad checks", ""),
        "skipped_checks": labels.get("Skipped checks and concrete blockers", ""),
        "residual_risk": labels.get("Residual risk", ""),
        "complete": status.get("complete", False),
        "active_rows": status.get("active_rows", []),
        "eligible_rows": status.get("eligible_rows", []),
        "incomplete_rows": status.get("incomplete_rows", []),
        "coverage_errors": status.get("coverage_errors", []),
        "test_evidence_summary": evidence_summary,
        "event_count": len(events),
        "last_transition": (events[-1].get("ts", "") if events else ""),
        "rows_with_transitions": sorted(last_transitions),
        "done_rows_missing_evidence": missing_evidence_rows,
    }
    return [], report


def print_text(report: dict) -> None:
    print("Workflow report")
    for key in (
        "task",
        "mode",
        "pass_fail_outcome",
        "user_problem",
        "product_value",
        "success_evidence",
        "focused_checks",
        "broad_checks",
        "skipped_checks",
        "residual_risk",
    ):
        print(f"- {key.replace('_', ' ')}: {report.get(key) or 'N/A'}")
    print(f"- complete: {'yes' if report.get('complete') else 'no'}")
    print(f"- active rows: {', '.join(report.get('active_rows') or []) or 'none'}")
    print(f"- eligible rows: {', '.join(report.get('eligible_rows') or []) or 'none'}")
    print(f"- incomplete rows: {', '.join(report.get('incomplete_rows') or []) or 'none'}")
    coverage_errors = report.get("coverage_errors") or []
    print(f"- coverage errors: {len(coverage_errors)}")
    for error in coverage_errors:
        print(f"  - {error}")
    if report.get("event_count"):
        print(f"- status events: {report['event_count']} (last at {report.get('last_transition') or 'unknown'})")
    missing_evidence = report.get("done_rows_missing_evidence") or []
    if missing_evidence:
        print(f"- DONE rows without recorded or waived evidence: {', '.join(missing_evidence)}")
    evidence_summary = report.get("test_evidence_summary") or {}
    if evidence_summary:
        print(f"- test evidence: {report.get('test_evidence')}")
        print(
            "- latest test evidence results: "
            f"{evidence_summary.get('latest_passed', 0)} passed, "
            f"{evidence_summary.get('latest_failed', 0)} failed, "
            f"{evidence_summary.get('latest_count', 0)} latest checks"
        )
        print(
            "- historical test evidence results: "
            f"{evidence_summary.get('passed', 0)} passed, {evidence_summary.get('failed', 0)} failed, "
            f"{evidence_summary.get('count', 0)} total records"
        )
        print(f"- test evidence rows: {', '.join(evidence_summary.get('rows') or []) or 'none'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a workflow completion report.")
    parser.add_argument("--plan", required=True, help="Filled workflow plan markdown file.")
    parser.add_argument("--issues", required=True, help="Issue CSV file.")
    parser.add_argument("--evidence", help="Optional JSONL test evidence file from record_test_evidence.py.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    parser.add_argument("--require-complete", action="store_true", help="Exit non-zero unless the workflow is complete.")
    parser.add_argument(
        "--require-evidence",
        action="store_true",
        help="Exit non-zero when any Dev-DONE row has neither passing recorded evidence nor a manual/skip event.",
    )
    args = parser.parse_args()

    plan_path = Path(args.plan)
    issue_csv_path = Path(args.issues)
    if not plan_path.exists():
        return fail(f"plan not found: {plan_path}")
    if not issue_csv_path.exists():
        return fail(f"issue CSV not found: {issue_csv_path}")

    evidence_path = Path(args.evidence) if args.evidence else None
    if evidence_path and not evidence_path.exists():
        return fail(f"test evidence not found: {evidence_path}")

    errors, report = build_report(plan_path, issue_csv_path, evidence_path)
    if args.json:
        print(json.dumps({"errors": errors, **report}, indent=2))
    elif errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
    else:
        print_text(report)

    if errors:
        return 1
    if args.require_complete and not report.get("complete"):
        return 1
    if args.require_evidence and report.get("done_rows_missing_evidence"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
