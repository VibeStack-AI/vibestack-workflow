#!/usr/bin/env python3
"""Validate that worker changes stay inside the assigned issue row scope."""

from __future__ import annotations

import argparse
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

from plan_utils import (
    sensitive_path_tokens,
    get_repo_root,
    parse_notes_fields,
    path_has_token,
    read_csv_records,
    split_pipe,
)
from validate_issues_csv import REQUIRED_COLUMNS, validate_issues_csv

FILES_SENTINELS = {"N/A", "external", "TBD"}


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def normalize_changed_path(path: str, repo_root: Path) -> str:
    raw = Path(path.strip())
    if raw.is_absolute():
        try:
            return raw.resolve().relative_to(repo_root).as_posix()
        except ValueError:
            return raw.as_posix()
    normalized = raw.as_posix()
    return normalized[2:] if normalized.startswith("./") else normalized


def row_by_id(issue_csv: Path, issue_id: str) -> dict[str, str]:
    rows = read_csv_records(issue_csv, REQUIRED_COLUMNS)
    for row in rows:
        if row["ID"].strip() == issue_id:
            return row
    raise ValueError(f"row not found: {issue_id}")


def allowed_file_specs(row: dict[str, str]) -> list[str]:
    return [item for item in split_pipe(row["Files"]) if item not in FILES_SENTINELS and not item.startswith("module:")]


def path_matches_spec(path: str, spec: str) -> bool:
    clean_spec = spec.strip()
    if clean_spec.startswith("./"):
        clean_spec = clean_spec[2:]
    clean_spec = clean_spec.rstrip("/")
    if any(char in clean_spec for char in "*?[]"):
        return fnmatch.fnmatch(path, clean_spec)
    return path == clean_spec or path.startswith(clean_spec + "/")


def is_sensitive_path(path: str) -> bool:
    return any(path_has_token(path, token) for token in sensitive_path_tokens())


def changed_files_from_git(repo_root: Path, base_ref: str | None = None) -> list[str]:
    command = ["git", "diff", "--name-only"]
    if base_ref:
        command.append(base_ref)
    result = subprocess.run(
        command,
        cwd=repo_root,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git diff failed")
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def validate_worker_scope(
    issue_csv: Path,
    issue_id: str,
    changed_files: list[str],
    *,
    allow_sensitive: bool = False,
    repo_root: Path | None = None,
) -> tuple[list[str], dict]:
    repo_root = repo_root or get_repo_root(Path(__file__))
    csv_errors = validate_issues_csv(issue_csv)
    if csv_errors:
        return [f"invalid issue CSV: {error}" for error in csv_errors], {}

    row = row_by_id(issue_csv, issue_id)
    notes = parse_notes_fields(row["Notes"])
    delegation = notes.get("Delegation", "").lower()
    specs = allowed_file_specs(row)
    normalized_changes = [normalize_changed_path(path, repo_root) for path in changed_files]
    errors: list[str] = []
    outside_scope: list[str] = []
    sensitive_changes: list[str] = []

    for changed_file in normalized_changes:
        if not specs or not any(path_matches_spec(changed_file, spec) for spec in specs):
            outside_scope.append(changed_file)
        if is_sensitive_path(changed_file):
            sensitive_changes.append(changed_file)

    if outside_scope:
        errors.append(
            f"{issue_id}: changed file(s) outside row Files scope: {'|'.join(sorted(outside_scope))}"
        )
    if "worker" in delegation and sensitive_changes and not allow_sensitive:
        errors.append(
            f"{issue_id}: worker changed sensitive path(s) requiring main-session review: "
            + "|".join(sorted(sensitive_changes))
        )

    details = {
        "issue_csv": str(issue_csv),
        "row": issue_id,
        "delegation": notes.get("Delegation", ""),
        "allowed_files": specs,
        "changed_files": normalized_changes,
        "outside_scope": sorted(outside_scope),
        "sensitive_changes": sorted(sensitive_changes),
    }
    return errors, details


def print_text(details: dict) -> None:
    print("Worker scope validation")
    print(f"- issue CSV: {details['issue_csv']}")
    print(f"- row: {details['row']}")
    print(f"- delegation: {details.get('delegation') or 'N/A'}")
    print(f"- allowed files: {', '.join(details.get('allowed_files') or []) or 'none'}")
    print(f"- changed files: {', '.join(details.get('changed_files') or []) or 'none'}")
    print(f"- outside scope: {', '.join(details.get('outside_scope') or []) or 'none'}")
    print(f"- sensitive changes: {', '.join(details.get('sensitive_changes') or []) or 'none'}")
    print("Worker scope validation passed")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate worker changed files against one issue row.")
    parser.add_argument("issue_csv", help="Path to the issue CSV file.")
    parser.add_argument("--id", required=True, help="Issue row ID.")
    parser.add_argument("--changed-file", action="append", default=[], help="Changed file path. Repeat as needed.")
    parser.add_argument("--from-git", action="store_true", help="Read changed files from git diff --name-only.")
    parser.add_argument("--base-ref", help="Optional base ref for git diff --name-only <base-ref>.")
    parser.add_argument("--allow-sensitive", action="store_true", help="Allow sensitive worker paths after main-session review.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    issue_csv = Path(args.issue_csv)
    if not issue_csv.exists():
        return fail(f"issue CSV not found: {issue_csv}")

    repo_root = get_repo_root(Path(__file__))
    changed_files = list(args.changed_file)
    if args.from_git:
        try:
            changed_files.extend(changed_files_from_git(repo_root, args.base_ref))
        except RuntimeError as exc:
            return fail(str(exc))
    if not changed_files:
        return fail("provide --changed-file or --from-git")

    try:
        errors, details = validate_worker_scope(
            issue_csv,
            args.id,
            changed_files,
            allow_sensitive=args.allow_sensitive,
            repo_root=repo_root,
        )
    except ValueError as exc:
        return fail(str(exc))

    if args.json:
        print(json.dumps({"errors": errors, **details}, indent=2))
    elif errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
    else:
        print_text(details)

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
