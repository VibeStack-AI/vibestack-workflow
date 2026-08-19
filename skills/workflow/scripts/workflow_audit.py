#!/usr/bin/env python3
"""Audit local workflow plan and issue CSV state."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from plan_utils import get_issues_dir, get_plans_dir, parse_frontmatter, read_csv_records
from validate_issues_csv import REQUIRED_COLUMNS, validate_issues_csv


def path_is_stale(path: Path, *, now: float, stale_seconds: int) -> bool:
    try:
        return now - path.stat().st_mtime > stale_seconds
    except FileNotFoundError:
        return False


def read_status(path: Path) -> dict:
    if not path.exists():
        return {"valid": False, "errors": ["missing issue CSV"], "complete": False, "active": False}

    try:
        errors = validate_issues_csv(path)
    except FileNotFoundError:
        return {"valid": False, "errors": ["missing issue CSV"], "complete": False, "active": False}
    if errors:
        return {"valid": False, "errors": errors, "complete": False, "active": False}

    try:
        rows = read_csv_records(path, REQUIRED_COLUMNS)
    except FileNotFoundError:
        return {"valid": False, "errors": ["missing issue CSV"], "complete": False, "active": False}
    except ValueError:
        return {"valid": False, "errors": ["invalid header"], "complete": False, "active": False}

    complete = all(
        row["Dev_Status"].strip() == "DONE"
        and row["Review1_Status"].strip() == "DONE"
        and row["Regression_Status"].strip() == "DONE"
        for row in rows
    )
    active = any(
        row["Dev_Status"].strip() == "DOING"
        or row["Review1_Status"].strip() == "DOING"
        or row["Regression_Status"].strip() == "DOING"
        for row in rows
    )
    return {"valid": True, "errors": [], "complete": complete, "active": active, "row_count": len(rows)}


def plan_summary(path: Path) -> dict:
    try:
        frontmatter = parse_frontmatter(path)
    except FileNotFoundError as exc:
        frontmatter = {"error": str(exc), "missing": True}
    except ValueError as exc:
        frontmatter = {"error": str(exc)}
    return {
        "path": str(path),
        "stem": path.stem,
        "task": frontmatter.get("task", ""),
        "created_at": frontmatter.get("created_at", ""),
        "complexity": frontmatter.get("complexity", ""),
        "valid_frontmatter": "error" not in frontmatter,
        "missing": bool(frontmatter.get("missing")),
    }


def build_audit(stale_days: int) -> dict:
    plans_dir = get_plans_dir()
    issues_dir = get_issues_dir()
    plan_files = sorted(plans_dir.glob("*.md")) if plans_dir.exists() else []
    issue_files = sorted(issues_dir.glob("*.csv")) if issues_dir.exists() else []
    issue_by_stem = {path.stem: path for path in issue_files}
    plan_by_stem = {path.stem: path for path in plan_files}
    now = time.time()
    stale_seconds = stale_days * 24 * 60 * 60

    workflows: list[dict] = []
    for plan in plan_files:
        item = plan_summary(plan)
        if item.get("missing"):
            continue
        issue_path = issue_by_stem.get(plan.stem)
        item["issue_csv"] = str(issue_path) if issue_path else None
        if issue_path:
            status = read_status(issue_path)
            item.update(status)
            item["stale"] = bool(
                not status.get("complete") and path_is_stale(issue_path, now=now, stale_seconds=stale_seconds)
            )
        else:
            item.update({"valid": False, "errors": ["missing matching issue CSV"], "complete": False, "active": False})
            item["stale"] = path_is_stale(plan, now=now, stale_seconds=stale_seconds)
        workflows.append(item)

    orphan_issues = []
    for path in issue_files:
        if path.stem in plan_by_stem:
            continue
        orphan_issues.append(
            {
                "path": str(path),
                "stem": path.stem,
                **read_status(path),
                "stale": path_is_stale(path, now=now, stale_seconds=stale_seconds),
            }
        )
    lock_files = sorted(issues_dir.glob("*.lock")) if issues_dir.exists() else []
    return {
        "workflows": workflows,
        "orphan_issues": orphan_issues,
        "lock_files": [str(path) for path in lock_files],
        "stale_days": stale_days,
    }


def status_markers(item: dict, *, ignore_stale: bool) -> list[str]:
    markers = []
    if item.get("active"):
        markers.append("active")
    if item.get("complete"):
        markers.append("complete")
    elif not item.get("active"):
        markers.append("incomplete")
    if item.get("stale") and not ignore_stale:
        markers.append("stale")
    if item.get("errors"):
        markers.append("errors")
    return markers


def should_print_quiet_workflow(item: dict, *, current_only: bool, ignore_stale: bool) -> bool:
    if current_only:
        return True
    if item.get("active") or item.get("errors") or item.get("issue_csv") is None:
        return True
    return bool(item.get("stale") and not ignore_stale)


def filtered_audit(audit: dict, *, current_only: bool, active_only: bool, ignore_stale: bool) -> dict:
    workflows = [dict(item) for item in audit["workflows"]]
    orphan_issues = [dict(item) for item in audit["orphan_issues"]]
    lock_files = list(audit["lock_files"])

    if current_only:
        workflows = workflows[-1:] if workflows else []
        orphan_issues = []
        lock_files = []
    elif active_only:
        workflows = [item for item in workflows if item.get("active")]
        orphan_issues = [item for item in orphan_issues if item.get("active")]

    if ignore_stale:
        for item in workflows:
            item["stale_ignored"] = bool(item.get("stale"))
            item["stale"] = False
        for item in orphan_issues:
            item["stale_ignored"] = bool(item.get("stale"))
            item["stale"] = False

    return {
        **audit,
        "workflows": workflows,
        "orphan_issues": orphan_issues,
        "lock_files": lock_files,
        "total_workflows": len(audit["workflows"]),
        "total_orphan_issues": len(audit["orphan_issues"]),
        "total_lock_files": len(audit["lock_files"]),
        "current_only": current_only,
        "active_only": active_only,
        "ignore_stale": ignore_stale,
    }


def print_text(audit: dict, *, quiet: bool) -> None:
    print("Workflow audit")
    print(f"- stale threshold days: {audit['stale_days']}")
    if "total_workflows" in audit:
        print(f"- workflows: {len(audit['workflows'])} shown / {audit['total_workflows']} total")
        print(f"- orphan issues: {len(audit['orphan_issues'])} shown / {audit['total_orphan_issues']} total")
        print(f"- lock files: {len(audit['lock_files'])} shown / {audit['total_lock_files']} total")
    else:
        print(f"- workflows: {len(audit['workflows'])}")
        print(f"- orphan issues: {len(audit['orphan_issues'])}")
        print(f"- lock files: {len(audit['lock_files'])}")
    printed = 0
    for item in audit["workflows"]:
        if quiet and not should_print_quiet_workflow(
            item,
            current_only=bool(audit.get("current_only")),
            ignore_stale=bool(audit.get("ignore_stale")),
        ):
            continue
        markers = status_markers(item, ignore_stale=bool(audit.get("ignore_stale")))
        status = ", ".join(markers) or "idle"
        print(f"- {item['stem']}: {status}")
        printed += 1
    for item in audit["orphan_issues"]:
        if quiet and item.get("stale") and audit.get("ignore_stale") and not item.get("active") and not item.get("errors"):
            continue
        print(f"- orphan issue: {item['path']}")
        printed += 1
    for path in audit["lock_files"]:
        print(f"- lock file: {path}")
        printed += 1
    if quiet and printed == 0:
        print("- no workflow rows matched the selected filters")


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit local workflow plan and issue CSV state.")
    parser.add_argument("--stale-days", type=int, default=7, help="Age threshold for stale incomplete workflows.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    parser.add_argument("--current-only", action="store_true", help="Show only the newest plan-backed workflow.")
    parser.add_argument("--active-only", action="store_true", help="Show only workflows with active DOING status.")
    parser.add_argument("--quiet", action="store_true", help="Show summary plus current or problem workflow rows only.")
    parser.add_argument("--ignore-stale", action="store_true", help="Suppress stale markers and stale-only failures.")
    parser.add_argument("--fail-on-stale", action="store_true", help="Exit non-zero when stale or orphaned state is found.")
    args = parser.parse_args()

    audit = filtered_audit(
        build_audit(args.stale_days),
        current_only=args.current_only,
        active_only=args.active_only,
        ignore_stale=args.ignore_stale,
    )
    if args.json:
        print(json.dumps(audit, indent=2))
    else:
        print_text(audit, quiet=args.quiet)

    if args.fail_on_stale:
        has_stale = any(item.get("stale") for item in audit["workflows"]) or any(
            item.get("stale") for item in audit["orphan_issues"]
        )
        has_orphans = bool(audit["orphan_issues"] or audit["lock_files"])
        return 1 if has_stale or has_orphans else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
