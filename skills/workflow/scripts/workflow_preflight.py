#!/usr/bin/env python3
"""Run pre-execution checks before a real workflow implementation pass."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from plan_delegation import build_parallel_groups, classify_row, read_rows as read_issue_rows, validate_parallel_batch
from plan_quality_lint import lint_plan
from plan_utils import get_repo_root, split_pipe
from validate_issue_readiness import validate_issue_readiness
from validate_issues_csv import validate_issues_csv
from validate_plan import validate_plan_content
from validate_requirement_coverage import validate_coverage
from validate_worker_evidence import validate_worker_evidence
from workflow_status import build_status


WORKFLOW_DIRTY_PREFIXES = (
    ".codex/skills/vibestack-workflow/",
    ".codex/hooks/",
    ".agents/skills/vibestack-workflow/",
    ".agents/skills/vibestack-validation/",
)

WORKFLOW_DIRTY_FILES = {
    ".codex/hooks.json",
    "backend/tests/test_vibestack_workflow_scripts.py",
}


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def git_status_lines(repo_root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "status", "--short"],
        cwd=repo_root,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git status failed")
    return [line for line in result.stdout.splitlines() if line.strip()]


def git_status_paths(line: str) -> list[str]:
    raw_path = line[3:].strip() if len(line) > 3 else line.strip()
    return [part.strip().strip('"') for part in raw_path.split(" -> ") if part.strip()]


def is_workflow_dirty_path(path: str) -> bool:
    normalized = path.replace("\\", "/")
    return normalized in WORKFLOW_DIRTY_FILES or any(
        normalized.startswith(prefix) for prefix in WORKFLOW_DIRTY_PREFIXES
    )


def split_dirty_lines(lines: list[str]) -> tuple[list[str], list[str]]:
    workflow_lines: list[str] = []
    source_lines: list[str] = []
    for line in lines:
        paths = git_status_paths(line)
        if paths and all(is_workflow_dirty_path(path) for path in paths):
            workflow_lines.append(line)
        else:
            source_lines.append(line)
    return workflow_lines, source_lines


def generated_python_files(repo_root: Path) -> list[str]:
    roots = [
        repo_root / ".codex" / "skills" / "vibestack-workflow",
        repo_root / ".codex" / "hooks",
        repo_root / ".agents" / "skills",
    ]
    found: list[str] = []
    for root in roots:
        if not root.exists():
            continue
        for pattern in ("__pycache__", "*.pyc"):
            found.extend(path.relative_to(repo_root).as_posix() for path in root.rglob(pattern))
    return sorted(found)


def lock_files(repo_root: Path) -> list[str]:
    found: list[str] = []
    for directory_name in ("issues", "plan"):
        directory = repo_root / directory_name
        if directory.exists():
            found.extend(path.relative_to(repo_root).as_posix() for path in directory.rglob("*.lock"))
    return sorted(found)


def delegation_details(issue_csv: Path) -> tuple[list[str], dict]:
    try:
        rows = read_issue_rows(issue_csv)
    except ValueError as exc:
        return [str(exc)], {}
    rows_by_id = {row["ID"].strip(): row for row in rows}
    classifications = [classify_row(row, rows_by_id) for row in rows]
    groups = build_parallel_groups(classifications, rows_by_id)
    return [], {
        "rows": classifications,
        "parallel_groups": groups,
        "parallel_batches": groups,
        "rows_by_id": rows_by_id,
    }


def build_preflight_report(
    plan_path: Path,
    issue_csv_path: Path,
    *,
    allow_dirty: bool = False,
    allow_active: bool = False,
    skip_git: bool = False,
    batch: str | None = None,
    repo_root: Path | None = None,
) -> dict:
    repo_root = repo_root or get_repo_root(Path(__file__))
    errors: list[str] = []
    warnings: list[str] = []

    if not plan_path.exists():
        errors.append(f"plan not found: {plan_path}")
    if not issue_csv_path.exists():
        errors.append(f"issue CSV not found: {issue_csv_path}")
    if errors:
        return {
            "plan": str(plan_path),
            "issue_csv": str(issue_csv_path),
            "errors": errors,
            "warnings": warnings,
            "ready": False,
        }

    plan_text = plan_path.read_text(encoding="utf-8")
    plan_errors = validate_plan_content(plan_text)
    plan_errors.extend(lint_plan(plan_path))
    issue_errors = validate_issues_csv(issue_csv_path)
    readiness_errors = validate_issue_readiness(issue_csv_path) if not issue_errors else []
    worker_evidence_errors = validate_worker_evidence(issue_csv_path) if not issue_errors else []
    coverage_errors, _ = validate_coverage(plan_path, issue_csv_path) if not issue_errors else ([], {})
    status_errors, status = build_status(issue_csv_path, plan_path) if not issue_errors else ([], {})
    delegation_errors, delegation = delegation_details(issue_csv_path) if not issue_errors else ([], {})

    errors.extend(f"plan: {error}" for error in plan_errors)
    errors.extend(f"issue CSV: {error}" for error in issue_errors)
    errors.extend(f"issue readiness: {error}" for error in readiness_errors)
    errors.extend(f"worker evidence: {error}" for error in worker_evidence_errors)
    errors.extend(f"coverage: {error}" for error in coverage_errors)
    errors.extend(f"status: {error}" for error in status_errors)
    errors.extend(f"delegation: {error}" for error in delegation_errors)

    active_rows = status.get("active_rows") or []
    if active_rows and not allow_active:
        errors.append("active workflow row(s) already in progress: " + "|".join(active_rows))

    if batch and delegation:
        batch_ids = split_pipe(batch)
        batch_errors = validate_parallel_batch(batch_ids, delegation["rows"], delegation["rows_by_id"])
        errors.extend(f"parallel batch: {error}" for error in batch_errors)
    else:
        batch_errors = []

    generated_files = generated_python_files(repo_root)
    if generated_files:
        errors.append("generated Python cache files found: " + "|".join(generated_files))

    locks = lock_files(repo_root)
    if locks:
        errors.append("workflow lock files exist: " + "|".join(locks))

    dirty_lines: list[str] = []
    if not skip_git:
        try:
            dirty_lines = git_status_lines(repo_root)
        except RuntimeError as exc:
            errors.append(str(exc))
        if dirty_lines:
            workflow_dirty_lines, source_dirty_lines = split_dirty_lines(dirty_lines)
            if workflow_dirty_lines:
                warnings.append("workflow-local worktree changes present: " + "|".join(workflow_dirty_lines))
            if source_dirty_lines:
                message = "git worktree has existing product/source changes: " + "|".join(source_dirty_lines)
                if allow_dirty:
                    warnings.append(message)
                else:
                    errors.append(message)

    report = {
        "plan": str(plan_path),
        "issue_csv": str(issue_csv_path),
        "ready": not errors,
        "errors": errors,
        "warnings": warnings,
        "status": status,
        "delegation": {
            "rows": delegation.get("rows", []),
            "parallel_groups": delegation.get("parallel_groups", []),
            "parallel_batches": delegation.get("parallel_batches", []),
        }
        if delegation
        else {},
        "requested_batch": batch,
        "batch_errors": batch_errors,
        "git_dirty_lines": dirty_lines,
        "generated_python_files": generated_files,
        "lock_files": locks,
    }
    return report


def print_text(report: dict) -> None:
    print("Workflow preflight")
    print(f"- plan: {report['plan']}")
    print(f"- issue CSV: {report['issue_csv']}")
    print(f"- ready: {'yes' if report.get('ready') else 'no'}")
    status = report.get("status") or {}
    if status:
        print(f"- active rows: {', '.join(status.get('active_rows') or []) or 'none'}")
        print(f"- eligible rows: {', '.join(status.get('eligible_rows') or []) or 'none'}")
    groups = (report.get("delegation") or {}).get("parallel_batches") or []
    print(f"- parallel batches: {', '.join('|'.join(group) for group in groups) or 'none'}")
    for warning in report.get("warnings") or []:
        print(f"- warning: {warning}")
    for error in report.get("errors") or []:
        print(f"- error: {error}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run pre-execution workflow checks.")
    parser.add_argument("--plan", required=True, help="Filled workflow plan markdown file.")
    parser.add_argument("--issues", required=True, help="Issue CSV file.")
    parser.add_argument("--batch", help="Optional proposed parallel batch such as A1|A2.")
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help="Warn instead of failing on existing product/source git worktree changes.",
    )
    parser.add_argument("--allow-active", action="store_true", help="Warn externally instead of failing on active DOING rows.")
    parser.add_argument("--skip-git", action="store_true", help="Skip git status checks.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    report = build_preflight_report(
        Path(args.plan),
        Path(args.issues),
        allow_dirty=args.allow_dirty,
        allow_active=args.allow_active,
        skip_git=args.skip_git,
        batch=args.batch,
    )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_text(report)
    return 0 if report.get("ready") else 1


if __name__ == "__main__":
    raise SystemExit(main())
