#!/usr/bin/env python3
"""Plan safe issue CSV delegation and parallel groups."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from plan_utils import (
    allowed_contract_domains,
    parse_notes_fields,
    path_has_token,
    read_csv_records,
    sensitive_path_tokens,
    split_pipe,
    text_has_any_token,
    text_has_token,
)
from profile import load_profile
from validate_issue_readiness import is_regression_row
from validate_issues_csv import REQUIRED_COLUMNS, validate_issues_csv


def _advisory_risk_tokens() -> set[str]:
    """Advisory-only token scan from the project profile.

    Matches are reported as warnings so a human or the main session can
    double-check, but they never block delegation by themselves; blocking
    decisions come from Files paths and explicit Notes fields.
    """
    return load_profile().advisory_risk_tokens()


def _deep_key_prefixes() -> tuple[str, ...]:
    """Paths that need finer file-ownership granularity than the default."""
    return load_profile().deep_key_prefixes()


# Heuristic contract-domain fallback, used only when the row has no explicit
# 'Contract domains:' Notes field. Scans Title/Description/Files only, never
# boilerplate-rich columns like Acceptance or Notes.
FALLBACK_DOMAIN_TOKENS = {
    "api": {"api", "endpoint", "route", "contract"},
    "auth": {"auth", "permission", "token", "session"},
    "data-model": {"model", "orm", "migration", "migrations", "schema"},
    "shared-service": {"shared", "common", "service"},
}

FILES_SENTINELS = {"N/A", "external", "TBD"}


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def read_rows(path: Path) -> list[dict[str, str]]:
    return read_csv_records(path, REQUIRED_COLUMNS)


def split_list(value: str) -> list[str]:
    return split_pipe(value)


def file_keys(row: dict[str, str]) -> set[str]:
    keys: set[str] = set()
    for file_part in split_list(row["Files"]):
        if file_part in FILES_SENTINELS or file_part.startswith("module:"):
            keys.add(file_part)
            continue
        normalized = file_part.rstrip("/")
        parts = normalized.split("/")
        depth = 4 if any(normalized.startswith(prefix) for prefix in _deep_key_prefixes()) else 3
        if len(parts) >= 2:
            keys.add("/".join(parts[: min(depth, len(parts))]))
        else:
            keys.add(normalized)
    return keys


def sensitive_files(row: dict[str, str]) -> list[str]:
    found: list[str] = []
    for file_part in split_list(row["Files"]):
        if file_part in FILES_SENTINELS or file_part.startswith("module:"):
            continue
        if any(path_has_token(file_part, token) for token in sensitive_path_tokens()):
            found.append(file_part)
    return sorted(found)


def conflict_domains(row: dict[str, str], notes: dict[str, str]) -> tuple[set[str], list[str]]:
    """Return (domains, warnings). Explicit Notes field wins; heuristic is fallback."""
    explicit = notes.get("Contract domains", "").strip()
    if explicit:
        domains = {
            domain.lower()
            for domain in split_list(explicit)
            if domain.lower() in allowed_contract_domains() and domain.lower() != "none"
        }
        return domains, []

    text = " ".join([row["Title"], row["Description"], row["Files"]]).lower()
    declared = allowed_contract_domains()
    domains = {
        domain
        for domain, tokens in FALLBACK_DOMAIN_TOKENS.items()
        if domain in declared and text_has_any_token(text, tokens)
    }
    warnings = []
    if domains:
        warnings.append(
            "contract domains inferred heuristically; add an explicit 'Contract domains:' Notes field"
        )
    return domains, warnings


def dependencies_complete(row: dict[str, str], rows_by_id: dict[str, dict[str, str]]) -> tuple[bool, list[str]]:
    dependencies = row["Dependencies"].strip()
    if dependencies == "none":
        return True, []
    incomplete: list[str] = []
    for dependency in split_list(dependencies):
        dependency_row = rows_by_id.get(dependency)
        if not dependency_row or dependency_row["Dev_Status"].strip() != "DONE":
            incomplete.append(dependency)
    return not incomplete, incomplete


def classify_row(row: dict[str, str], rows_by_id: dict[str, dict[str, str]]) -> dict:
    notes = parse_notes_fields(row["Notes"])
    delegation = notes.get("Delegation", "").lower()
    complete, incomplete_dependencies = dependencies_complete(row, rows_by_id)
    reasons: list[str] = []
    warnings: list[str] = []

    if row["Dev_Status"].strip() == "DONE":
        reasons.append("already implemented")
    if not complete:
        reasons.append("waiting on dependencies: " + "|".join(incomplete_dependencies))
    if not delegation:
        reasons.append("missing Delegation note")
    elif "main-session" in delegation:
        reasons.append("Delegation note requires main-session ownership")
    elif "worker" not in delegation:
        reasons.append("Delegation note does not mark the row worker-eligible")
    if is_regression_row(row):
        reasons.append("regression or completeness rows stay in the main session")
    row_sensitive_files = sensitive_files(row)
    if row_sensitive_files:
        reasons.append("sensitive file ownership requires main-session review: " + "|".join(row_sensitive_files))

    domains, domain_warnings = conflict_domains(row, notes)
    warnings.extend(domain_warnings)
    advisory_text = " ".join([row["Title"], row["Description"]]).lower()
    advisory_matches = sorted(token for token in _advisory_risk_tokens() if text_has_token(advisory_text, token))
    if advisory_matches:
        warnings.append("advisory risk tokens (verify before delegating): " + "|".join(advisory_matches))

    delegate = not reasons and "worker" in delegation
    parallel = delegate and complete

    return {
        "id": row["ID"].strip(),
        "title": row["Title"].strip(),
        "delegate": delegate,
        "parallel_candidate": parallel,
        "file_keys": sorted(file_keys(row)),
        "conflict_domains": sorted(domains),
        "reasons": reasons or ["bounded, dependency-complete, and marked worker-eligible"],
        "warnings": warnings,
    }


def validate_parallel_batch(
    batch_ids: list[str],
    classifications: list[dict],
    rows_by_id: dict[str, dict[str, str]],
) -> list[str]:
    errors: list[str] = []
    classification_by_id = {item["id"]: item for item in classifications}
    seen: set[str] = set()

    for issue_id in batch_ids:
        if issue_id in seen:
            errors.append(f"{issue_id}: duplicate row in parallel batch")
            continue
        seen.add(issue_id)
        item = classification_by_id.get(issue_id)
        if item is None:
            errors.append(f"{issue_id}: row does not exist")
            continue
        if not item["parallel_candidate"]:
            errors.append(f"{issue_id}: row is not a safe parallel worker candidate")

        row = rows_by_id.get(issue_id)
        if not row:
            continue
        dependencies = set(split_list(row["Dependencies"])) if row["Dependencies"].strip() != "none" else set()
        internal_dependencies = sorted(dependencies.intersection(batch_ids))
        if internal_dependencies:
            errors.append(
                f"{issue_id}: depends on row(s) in the same parallel batch: {'|'.join(internal_dependencies)}"
            )

    for left_index, left_id in enumerate(batch_ids):
        left = classification_by_id.get(left_id)
        if not left:
            continue
        left_files = set(left.get("file_keys") or [])
        left_domains = set(left.get("conflict_domains") or [])
        for right_id in batch_ids[left_index + 1 :]:
            right = classification_by_id.get(right_id)
            if not right:
                continue
            overlapping_files = sorted(left_files.intersection(right.get("file_keys") or []))
            if overlapping_files:
                errors.append(
                    f"{left_id}|{right_id}: overlapping file ownership: {'|'.join(overlapping_files)}"
                )
            overlapping_domains = sorted(left_domains.intersection(right.get("conflict_domains") or []))
            if overlapping_domains:
                errors.append(
                    f"{left_id}|{right_id}: shared contract domain: {'|'.join(overlapping_domains)}"
                )

    return errors


def build_parallel_groups(
    classifications: list[dict],
    rows_by_id: dict[str, dict[str, str]] | None = None,
) -> list[list[str]]:
    groups: list[list[str]] = []
    for item in classifications:
        if not item["parallel_candidate"]:
            continue
        placed = False
        for group in groups:
            candidate = [*group, item["id"]]
            if rows_by_id is None:
                current_files = set().union(*(set(row["file_keys"]) for row in classifications if row["id"] in group))
                has_conflict = not set(item["file_keys"]).isdisjoint(current_files)
            else:
                has_conflict = bool(validate_parallel_batch(candidate, classifications, rows_by_id))
            if not has_conflict:
                group.append(item["id"])
                placed = True
                break
        if not placed:
            groups.append([item["id"]])
    return groups


def print_text(classifications: list[dict], groups: list[list[str]]) -> None:
    print("Delegation plan")
    print()
    for item in classifications:
        status = "parallel-worker" if item["parallel_candidate"] else "main-session"
        print(f"- {item['id']}: {status}")
        print(f"  title: {item['title']}")
        print(f"  files: {', '.join(item['file_keys']) or 'none'}")
        print(f"  reasons: {'; '.join(item['reasons'])}")
        if item.get("warnings"):
            print(f"  warnings: {'; '.join(item['warnings'])}")
    print()
    print("Parallel groups")
    if not groups:
        print("- none")
    for index, group in enumerate(groups, start=1):
        print(f"- group {index}: {'|'.join(group)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan safe issue CSV delegation and parallel groups.")
    parser.add_argument("issue_csv", help="Path to the issue CSV file.")
    parser.add_argument("--batch", help="Validate a proposed parallel batch such as A1|A2.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    parser.add_argument("--skip-validation", action="store_true", help="Skip validate_issues_csv.py checks.")
    args = parser.parse_args()

    path = Path(args.issue_csv)
    if not path.exists():
        return fail(f"file not found: {path}")

    if not args.skip_validation:
        errors = validate_issues_csv(path)
        if errors:
            for error in errors:
                print(f"error: invalid issue CSV: {error}", file=sys.stderr)
            return 1

    try:
        rows = read_rows(path)
    except ValueError as exc:
        return fail(str(exc))

    rows_by_id = {row["ID"].strip(): row for row in rows}
    classifications = [classify_row(row, rows_by_id) for row in rows]
    groups = build_parallel_groups(classifications, rows_by_id)
    batch_errors = validate_parallel_batch(split_list(args.batch), classifications, rows_by_id) if args.batch else []

    if args.json:
        print(
            json.dumps(
                {
                    "rows": classifications,
                    "parallel_groups": groups,
                    "parallel_batches": groups,
                    "batch_errors": batch_errors,
                },
                indent=2,
            )
        )
    else:
        print_text(classifications, groups)
        if args.batch:
            print()
            print("Batch validation")
            if batch_errors:
                for error in batch_errors:
                    print(f"- error: {error}")
            else:
                print("- passed")
    return 1 if batch_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
