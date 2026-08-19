#!/usr/bin/env python3
"""Validate issues CSV schema and required fields."""

from __future__ import annotations

import csv
import argparse
import re
import sys
from io import StringIO
from pathlib import Path

from plan_utils import (
    ALLOWED_CONTRACT_DOMAINS,
    contains_cjk,
    dependency_cycles_from_rows,
    get_repo_root,
    parse_notes_fields,
    split_pipe,
    unresolved_placeholders,
)

REQUIRED_COLUMNS = [
    "ID",
    "Title",
    "Description",
    "Acceptance",
    "Test_Method",
    "Tools",
    "Dev_Status",
    "Review1_Status",
    "Regression_Status",
    "Files",
    "Dependencies",
    "Notes",
]

STATUS_FIELDS = {"Dev_Status", "Review1_Status", "Regression_Status"}
ALLOWED_STATUS = {"TODO", "DOING", "DONE"}
FILES_SENTINELS = {"N/A", "external", "TBD"}
DEPENDENCY_SENTINELS = {"none"}
TOOLS_SENTINELS = {"manual", "none"}
REQUIREMENTS_TRACE_RE = re.compile(r"\bRequirements:\s*R\d+(?:\|R\d+)*\b")
FIGMA_TRACE_RE = re.compile(r"\bFigma:\s*(?:none|F\d+(?:\|F\d+)*)\b")
FIGMA_ACTIVE_TRACE_RE = re.compile(r"\bFigma:\s*F\d+(?:\|F\d+)*\b")
ROLE_OWNER_RE = re.compile(r"\bRole owner:\s*[^;]+")
REVIEW_PERSONAS_RE = re.compile(r"\bReview personas:\s*[^;]+")
PERSONA_PACKS_RE = re.compile(r"\bPersona packs:\s*[^;]+")
DELEGATION_RE = re.compile(r"\bDelegation:\s*[^;]+")
ACCEPTANCE_EVIDENCE_RE = re.compile(r"\bAcceptance evidence:\s*[^;]+")
WORKER_EVIDENCE_RE = re.compile(r"\bWorker evidence:\s*[^;]+")
SCORE_SOURCE_RE = re.compile(r"\bScore source:\s*plan Persona Plan Review iteration \d+\b")


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def read_rows(handle) -> list[list[str]]:
    rows: list[list[str]] = []
    reader = csv.reader(handle)
    for row in reader:
        if any(cell.strip() for cell in row):
            rows.append(row)
    return rows


def dependency_cycles(rows: list[dict[str, str]]) -> list[str]:
    return dependency_cycles_from_rows(rows, empty_values=DEPENDENCY_SENTINELS)


def validate_rows(rows: list[list[str]]) -> list[str]:
    errors: list[str] = []
    if not rows:
        return ["csv is empty"]

    header = rows[0]
    if header != REQUIRED_COLUMNS:
        return [
            "invalid header. expected: "
            + ",".join(REQUIRED_COLUMNS)
            + " | got: "
            + ",".join(header)
        ]

    if len(rows) == 1:
        errors.append("csv must contain at least one issue row")

    seen_ids: set[str] = set()
    parsed_rows: list[tuple[int, dict[str, str]]] = []
    for idx, row in enumerate(rows[1:], start=2):
        if len(row) != len(REQUIRED_COLUMNS):
            errors.append(f"row {idx}: expected {len(REQUIRED_COLUMNS)} columns, got {len(row)}")
            continue

        row_data = dict(zip(REQUIRED_COLUMNS, row))
        parsed_rows.append((idx, row_data))
        for col, value in row_data.items():
            stripped = value.strip()
            if not stripped:
                errors.append(f"row {idx}: '{col}' is empty")
                continue
            if contains_cjk(stripped):
                errors.append(f"row {idx}: '{col}' contains non-English CJK text")
            if col in STATUS_FIELDS and stripped not in ALLOWED_STATUS:
                errors.append(f"row {idx}: '{col}' must be one of {sorted(ALLOWED_STATUS)}, got '{value}'")
            if col in {"Test_Method", "Files"} and re.search(
                r"\\(?:tests|frontend|backend|app|src|\.codex|plan|issues)\b", stripped
            ):
                errors.append(f"row {idx}: '{col}' must use forward slashes and valid CSV quoting")
            if col == "Test_Method" and stripped.count('"') % 2 != 0:
                errors.append(f"row {idx}: 'Test_Method' contains unbalanced quotes")
            if col == "Test_Method" and " | " in stripped and not stripped.lower().startswith("manual:"):
                errors.append(f"row {idx}: 'Test_Method' must not use shell pipes as command separators")
            if col not in STATUS_FIELDS:
                placeholders = unresolved_placeholders(stripped, include_tbd=True)
                if placeholders and not (col == "Files" and stripped == "TBD"):
                    errors.append(
                        f"row {idx}: '{col}' contains unresolved placeholder(s): {', '.join(placeholders)}"
                    )

        issue_id = row_data["ID"].strip()
        if issue_id in seen_ids:
            errors.append(f"row {idx}: duplicate ID '{issue_id}'")
        seen_ids.add(issue_id)

        notes = row_data["Notes"].strip()
        note_fields = parse_notes_fields(notes)
        if notes == "none":
            errors.append(f"row {idx}: Notes must include source traceability, not 'none'")
        else:
            if not REQUIREMENTS_TRACE_RE.search(notes):
                errors.append(f"row {idx}: Notes must include source traceability like 'Requirements: R1|R2'")
            if not FIGMA_TRACE_RE.search(notes):
                errors.append(f"row {idx}: Notes must include Figma traceability like 'Figma: F1|none'")
            required_notes_patterns = [
                (DELEGATION_RE, "Delegation"),
                (ACCEPTANCE_EVIDENCE_RE, "Acceptance evidence"),
                (WORKER_EVIDENCE_RE, "Worker evidence"),
            ]
            for pattern, label in required_notes_patterns:
                if not pattern.search(notes):
                    errors.append(f"row {idx}: Notes must include {label} traceability")
            delegation_value = note_fields.get("Delegation", "").lower()
            worker_evidence_value = note_fields.get("Worker evidence", "").lower()
            if "worker:" in delegation_value and worker_evidence_value == "none":
                errors.append(f"row {idx}: worker delegation requires worker evidence")
            if "required" in worker_evidence_value and "worker:" not in delegation_value and "when delegated" not in worker_evidence_value:
                errors.append(f"row {idx}: Worker evidence is required only for delegated worker rows")
            contract_domains_value = note_fields.get("Contract domains", "").strip()
            if contract_domains_value:
                invalid_domains = [
                    domain
                    for domain in split_pipe(contract_domains_value)
                    if domain.lower() not in ALLOWED_CONTRACT_DOMAINS
                ]
                if invalid_domains:
                    errors.append(
                        f"row {idx}: Contract domains must use {sorted(ALLOWED_CONTRACT_DOMAINS)}, got: "
                        + "|".join(invalid_domains)
                    )

        if row_data["Review1_Status"].strip() != "TODO" and row_data["Dev_Status"].strip() != "DONE":
            errors.append(f"row {idx}: Review1_Status cannot progress before Dev_Status is DONE")
        if row_data["Regression_Status"].strip() != "TODO" and row_data["Review1_Status"].strip() != "DONE":
            errors.append(f"row {idx}: Regression_Status cannot progress before Review1_Status is DONE")

        row_text = " ".join(value for key, value in row_data.items() if key != "Notes")
        figma_active = bool(FIGMA_ACTIVE_TRACE_RE.search(notes))
        figma_mentioned = "figma" in row_text.lower()
        if figma_mentioned and "Figma: none" in notes:
            errors.append(f"row {idx}: row mentions Figma but Notes says 'Figma: none'")
        if figma_active:
            combined_check_text = " ".join(
                [
                    row_data["Description"],
                    row_data["Acceptance"],
                    row_data["Test_Method"],
                    row_data["Notes"],
                ]
            ).lower()
            for required_word in ("screenshot", "desktop", "mobile"):
                if required_word not in combined_check_text:
                    errors.append(f"row {idx}: Figma row must include {required_word} verification")
            if "asset" not in combined_check_text and "provenance" not in combined_check_text:
                errors.append(f"row {idx}: Figma row must include asset provenance")

    repo_root = get_repo_root(Path(__file__))
    row_by_id = {row_data["ID"].strip(): row_data for _, row_data in parsed_rows}
    for idx, row_data in parsed_rows:
        issue_id = row_data["ID"].strip()
        dependencies = row_data["Dependencies"].strip()
        if dependencies not in DEPENDENCY_SENTINELS:
            for dependency in [item.strip() for item in dependencies.split("|") if item.strip()]:
                if dependency == issue_id:
                    errors.append(f"row {idx}: issue cannot depend on itself")
                if dependency not in seen_ids:
                    errors.append(f"row {idx}: dependency '{dependency}' does not match any issue ID")
                elif row_data["Dev_Status"].strip() in {"DOING", "DONE"}:
                    dependency_status = row_by_id[dependency]["Dev_Status"].strip()
                    if dependency_status != "DONE":
                        errors.append(
                            f"row {idx}: active or completed issue depends on incomplete issue '{dependency}'"
                        )

        tools = row_data["Tools"].strip()
        if not tools or (tools not in TOOLS_SENTINELS and ":" not in tools):
            errors.append(f"row {idx}: Tools must be 'manual', 'none', or server:tool format")

        notes = row_data["Notes"].strip()
        if not notes:
            errors.append(f"row {idx}: Notes is empty")

        files_value = row_data["Files"].strip()
        if files_value in FILES_SENTINELS or files_value.startswith("module:"):
            continue
        for file_part in [item.strip() for item in files_value.split("|") if item.strip()]:
            if any(char in file_part for char in "*?[]"):
                if not list(repo_root.glob(file_part)):
                    errors.append(f"row {idx}: file glob does not match anything: {file_part}")
                continue
            candidate = repo_root / file_part
            if not candidate.exists():
                errors.append(f"row {idx}: file path does not exist: {file_part}")

    errors.extend(dependency_cycles([row_data for _, row_data in parsed_rows]))
    return errors


def validate_issues_csv_content(content: str) -> list[str]:
    return validate_rows(read_rows(StringIO(content)))


def validate_issues_csv(path: Path) -> list[str]:
    if not path.exists():
        return [f"file not found: {path}"]

    with path.open(newline="", encoding="utf-8") as handle:
        return validate_rows(read_rows(handle))


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate workflow issue CSV schema and fields.")
    parser.add_argument("issue_csv", help="Path to the issue CSV file.")
    args = parser.parse_args()

    errors = validate_issues_csv(Path(args.issue_csv))
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
