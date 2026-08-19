#!/usr/bin/env python3
"""Preview or archive old local workflow plan and issue CSV pairs."""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

from plan_utils import file_lock, get_issues_dir, get_plans_dir, get_repo_root
from workflow_audit import read_status


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def archive_root() -> Path:
    return get_repo_root() / "tmp" / "dev-artifacts" / "workflow-archive"


def archive_candidates(older_than_days: int, *, completed_only: bool) -> list[tuple[Path, Path | None]]:
    plans_dir = get_plans_dir()
    issues_dir = get_issues_dir()
    if not plans_dir.exists():
        return []
    issue_by_stem = {path.stem: path for path in issues_dir.glob("*.csv")} if issues_dir.exists() else {}
    cutoff = time.time() - older_than_days * 24 * 60 * 60
    candidates: list[tuple[Path, Path | None]] = []
    for plan_path in sorted(plans_dir.glob("*.md")):
        issue_path = issue_by_stem.get(plan_path.stem)
        newest_mtime = max(plan_path.stat().st_mtime, issue_path.stat().st_mtime if issue_path else 0)
        if newest_mtime > cutoff:
            continue
        if completed_only:
            if not issue_path:
                continue
            status = read_status(issue_path)
            if not status.get("complete"):
                continue
        candidates.append((plan_path, issue_path))
    return candidates


def archive_pair(plan_path: Path, issue_path: Path | None, destination: Path) -> bool:
    """Move a plan/issue pair into the archive. Returns False when the issue CSV is locked."""
    destination.mkdir(parents=True, exist_ok=True)
    if issue_path and issue_path.exists():
        try:
            with file_lock(issue_path, timeout_seconds=2):
                shutil.move(str(plan_path), str(destination / plan_path.name))
                shutil.move(str(issue_path), str(destination / issue_path.name))
        except TimeoutError:
            return False
        return True
    shutil.move(str(plan_path), str(destination / plan_path.name))
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview or archive old local workflow files.")
    parser.add_argument("--older-than-days", type=int, default=30, help="Only archive workflows older than this many days.")
    parser.add_argument("--include-incomplete", action="store_true", help="Include incomplete workflows in the candidate set.")
    parser.add_argument("--execute", action="store_true", help="Move candidates into tmp/dev-artifacts/workflow-archive.")
    args = parser.parse_args()

    if args.older_than_days < 0:
        return fail("--older-than-days must be non-negative")

    candidates = archive_candidates(args.older_than_days, completed_only=not args.include_incomplete)
    print("Workflow archive")
    print(f"- mode: {'execute' if args.execute else 'dry-run'}")
    print(f"- candidates: {len(candidates)}")
    if not candidates:
        return 0

    destination = archive_root() / time.strftime("%Y-%m-%d_%H-%M-%S")
    skipped = 0
    for plan_path, issue_path in candidates:
        issue_label = issue_path.name if issue_path else "missing issue CSV"
        print(f"- {plan_path.name} + {issue_label}")
        if args.execute:
            if not archive_pair(plan_path, issue_path, destination):
                skipped += 1
                print(f"  warning: skipped; issue CSV is locked by another process: {issue_path}")
    if args.execute:
        print(f"- archived to: {destination}")
        if skipped:
            print(f"- skipped locked pairs: {skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
