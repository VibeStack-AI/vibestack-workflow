#!/usr/bin/env python3
"""Fill missing issue CSV Notes evidence fields."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from plan_utils import (
    atomic_write_text,
    file_lock,
    parse_notes_structured,
    read_csv_records,
    serialize_notes_fields,
    text_has_any_token,
    write_csv_text as build_csv_text,
)
from validate_issues_csv import REQUIRED_COLUMNS, validate_issues_csv_content

CONTRACT_DOMAIN_PATH_RULES = (
    ("backend/migrations", "data-model"),
    ("backend/app/models", "data-model"),
    ("backend/app/schemas", "api"),
    ("backend/app/api", "api"),
    ("backend/app/services/common", "shared-service"),
    ("backend/app/services", "api"),
    ("frontend-backoffice/src", "api"),
    ("frontend/src/utils/apiClient", "api"),
    ("frontend/src", "api"),
)


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def read_rows(path: Path) -> list[dict[str, str]]:
    return read_csv_records(path, REQUIRED_COLUMNS)


def write_csv_text(rows: list[dict[str, str]]) -> str:
    return build_csv_text(rows, REQUIRED_COLUMNS)


def infer_role(row: dict[str, str], scope: str) -> str:
    issue_id = row["ID"].strip().upper()
    title = row["Title"].lower()
    files = row["Files"].lower()

    if scope == "workflow-only" or ".codex/skills" in files or "workflow" in title:
        return "workflow-maintainer"
    if "backoffice" in title or "frontend-backoffice" in files or issue_id.startswith(("BO", "BW")):
        return "backoffice-frontend" if "frontend" in title or "frontend-backoffice" in files else "backend-api"
    if "frontend" in title or "frontend/src" in files or issue_id in {"F1", "F2", "W2", "P2", "A2"}:
        return "user-frontend"
    if "migration" in title or "migrations" in files:
        return "migration-data"
    if "shared" in title or scope == "whole-project":
        return "system-integrator"
    if text_has_any_token(title, ("regression", "completeness")):
        return "validation-reviewer"
    return "backend-api"


def infer_review_personas(role_owner: str, row: dict[str, str]) -> str:
    text = " ".join(row.values()).lower()
    reviewers: list[str] = []
    if role_owner not in {"api-contract", "validation-reviewer"} and text_has_any_token(
        text, ("api", "contract", "schema", "response")
    ):
        reviewers.append("api-contract")
    if text_has_any_token(text, ("auth", "permission", "security", "subscription", "entitlement")):
        reviewers.append("security-auth")
    reviewers.append("validation-reviewer")
    return "|".join(dict.fromkeys(reviewers))


def infer_delegation(row: dict[str, str]) -> str:
    text = " ".join(row.values()).lower()
    if "workflow scripts" in text or text_has_any_token(
        text, ("migration", "auth", "permission", "shared", "regression")
    ):
        return "main-session"
    if row["Dependencies"].strip() != "none":
        return "optional worker:bounded-after-dependencies"
    return "optional worker:bounded-row"


def infer_contract_domains(row: dict[str, str]) -> str:
    files = row["Files"].lower()
    text = " ".join([row["Title"], row["Description"]]).lower()
    domains: list[str] = []
    for prefix, domain in CONTRACT_DOMAIN_PATH_RULES:
        if prefix in files and domain not in domains:
            domains.append(domain)
    if text_has_any_token(text, ("auth", "permission", "entitlement", "subscription")):
        if "auth" not in domains:
            domains.append("auth")
    return "|".join(domains) if domains else "none"


def enrich_row(row: dict[str, str], scope: str, score_iteration: int) -> bool:
    original_notes = row["Notes"].strip()
    values, trailing = parse_notes_structured(original_notes)

    role_owner = values.get("Role owner") or infer_role(row, scope)
    review_personas = values.get("Review personas") or infer_review_personas(role_owner, row)
    persona_packs = values.get("Persona packs") or "|".join(dict.fromkeys([role_owner, *review_personas.split("|")]))

    values.setdefault("Requirements", "R1")
    values.setdefault("Figma", "none")
    values["Role owner"] = role_owner
    values["Review personas"] = review_personas
    values["Persona packs"] = persona_packs
    values.setdefault("Contract domains", infer_contract_domains(row))
    values.setdefault("Delegation", infer_delegation(row))
    values.setdefault("Acceptance evidence", "row Test_Method and row Acceptance")
    values.setdefault(
        "Worker evidence",
        "required when delegated otherwise none" if "worker:" in values["Delegation"] else "none",
    )
    values.setdefault("Score source", f"plan Persona Plan Review iteration {score_iteration}")

    updated_notes = serialize_notes_fields(values, trailing)
    row["Notes"] = updated_notes
    return updated_notes != original_notes


def main() -> int:
    parser = argparse.ArgumentParser(description="Fill missing issue CSV Notes evidence fields.")
    parser.add_argument("issue_csv", help="Path to the issue CSV file.")
    parser.add_argument("--scope", default="workflow-only", help="Workflow scope used for role inference.")
    parser.add_argument("--score-iteration", type=int, default=1, help="Persona Plan Review iteration number.")
    parser.add_argument("--dry-run", action="store_true", help="Print the enriched CSV without writing it.")
    args = parser.parse_args()

    path = Path(args.issue_csv)
    if not path.exists():
        return fail(f"file not found: {path}")

    try:
        with file_lock(path):
            try:
                rows = read_rows(path)
            except ValueError as exc:
                return fail(str(exc))

            changed = sum(1 for row in rows if enrich_row(row, args.scope, args.score_iteration))
            updated = write_csv_text(rows)
            errors = validate_issues_csv_content(updated)
            if errors:
                for error in errors:
                    print(f"error: enriched CSV invalid: {error}", file=sys.stderr)
                return 1

            if args.dry_run:
                print(updated, end="")
                return 0

            atomic_write_text(path, updated)
    except (TimeoutError, ValueError) as exc:
        return fail(str(exc))
    print(f"{path}: enriched {changed} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
