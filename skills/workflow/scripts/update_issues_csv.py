#!/usr/bin/env python3
"""Safely update status fields in a issue CSV."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from plan_utils import (
    append_events,
    atomic_write_text,
    contains_cjk,
    events_path_for,
    file_lock,
    lock_is_stale,
    now_iso,
    parse_notes_structured,
    read_csv_records,
    remove_stale_lock,
    serialize_notes_fields,
    split_pipe,
    write_csv_text as build_csv_text,
)
from plan_delegation import classify_row, validate_parallel_batch
from record_test_evidence import default_evidence_path, read_evidence
from validate_issues_csv import ALLOWED_STATUS, REQUIRED_COLUMNS, STATUS_FIELDS, validate_issues_csv_content

STRUCTURED_NOTE_KEY_RE = re.compile(
    r"^\s*(Requirements|Figma|Role owner|Review personas|Persona packs|Contract domains|"
    r"Delegation|Acceptance evidence|Worker evidence|Score source|Free notes)\s*:",
    re.IGNORECASE,
)
FORWARD_TRANSITIONS = {
    "Dev_Status": {("TODO", "DOING"), ("DOING", "DONE")},
    "Review1_Status": {("TODO", "DOING"), ("DOING", "DONE"), ("TODO", "DONE")},
    "Regression_Status": {("TODO", "DOING"), ("DOING", "DONE"), ("TODO", "DONE")},
}
PREREQUISITE_FIELD = {
    "Review1_Status": "Dev_Status",
    "Regression_Status": "Review1_Status",
}


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def read_csv(path: Path) -> list[dict[str, str]]:
    return read_csv_records(path, REQUIRED_COLUMNS)


def write_csv_text(rows: list[dict[str, str]]) -> str:
    return build_csv_text(rows, REQUIRED_COLUMNS)


def validate_note_text(note: str) -> str | None:
    if ";" in note:
        return "--note text must not contain ';' (Notes segment separator)"
    if contains_cjk(note):
        return "--note text must be English"
    if STRUCTURED_NOTE_KEY_RE.match(note):
        return "--note text must not start with a structured Notes key; it is stored under 'Free notes'"
    return None


def transition_error(row: dict[str, str], field: str, new_status: str) -> str | None:
    old_status = row[field].strip()
    if old_status == new_status:
        return None
    prerequisite = PREREQUISITE_FIELD.get(field)
    if (
        prerequisite
        and new_status in {"DOING", "DONE"}
        and row[prerequisite].strip() != "DONE"
    ):
        return f"{row['ID'].strip()}: {field} cannot progress before {prerequisite} is DONE"
    if (old_status, new_status) not in FORWARD_TRANSITIONS[field]:
        return (
            f"{row['ID'].strip()}: {field} transition {old_status} -> {new_status} "
            "is not a forward step; use stepwise updates or --force with --reason"
        )
    return None


def update_row(rows: list[dict[str, str]], issue_id: str, field: str, status: str, note: str | None) -> dict | None:
    for row in rows:
        if row["ID"].strip() != issue_id:
            continue
        old_status = row[field].strip()
        row[field] = status
        if note:
            values, trailing = parse_notes_structured(row["Notes"].strip())
            existing_free = values.get("Free notes", "")
            values["Free notes"] = f"{existing_free} | {note}" if existing_free else note
            row["Notes"] = serialize_notes_fields(values, trailing)
        return {"row": issue_id, "field": field, "from": old_status, "to": status}
    return None


def parse_set_expression(expression: str) -> tuple[str, str, str]:
    if ":" not in expression or "=" not in expression:
        raise ValueError("set expressions must use ISSUE_ID:FIELD=STATUS")
    issue_id, rest = expression.split(":", 1)
    field, status = rest.split("=", 1)
    issue_id = issue_id.strip()
    field = field.strip()
    status = status.strip()
    if not issue_id:
        raise ValueError("set expression issue ID cannot be empty")
    if field not in STATUS_FIELDS:
        raise ValueError(f"set expression field must be one of {sorted(STATUS_FIELDS)}")
    if status not in ALLOWED_STATUS:
        raise ValueError(f"set expression status must be one of {sorted(ALLOWED_STATUS)}")
    return issue_id, field, status


def apply_updates(
    rows: list[dict[str, str]],
    updates: list[tuple[str, str, str]],
    note: str | None,
    *,
    force: bool = False,
) -> list[dict]:
    missing: list[str] = []
    noted_issue_ids: set[str] = set()
    rows_by_id = {row["ID"].strip(): row for row in rows}
    events: list[dict] = []
    for issue_id, field, status in updates:
        row = rows_by_id.get(issue_id)
        if row is None:
            missing.append(issue_id)
            continue
        violation = transition_error(row, field, status)
        if violation and not force:
            raise ValueError(violation)
        row_note = note if issue_id not in noted_issue_ids else None
        event = update_row(rows, issue_id, field, status, row_note)
        if event is None:
            missing.append(issue_id)
            continue
        event["forced"] = bool(violation and force)
        events.append(event)
        if row_note:
            noted_issue_ids.add(issue_id)
    if missing:
        raise KeyError("issue ID not found: " + ", ".join(sorted(set(missing))))
    return events


def evidence_gate_errors(
    rows: list[dict[str, str]],
    updates: list[tuple[str, str, str]],
    *,
    issue_csv: Path,
    evidence_path: Path | None,
    manual_evidence: str | None,
    skip_evidence: bool,
) -> list[str]:
    """Rows newly marked Dev_Status=DONE must have passing recorded evidence."""
    rows_by_id = {row["ID"].strip(): row for row in rows}
    gated_rows = [
        issue_id
        for issue_id, field, status in updates
        if field == "Dev_Status"
        and status == "DONE"
        and rows_by_id.get(issue_id, {}).get("Dev_Status", "").strip() != "DONE"
    ]
    if not gated_rows or skip_evidence or manual_evidence:
        return []

    path = evidence_path or default_evidence_path(issue_csv, issue_csv.parent.parent)
    try:
        records = read_evidence(path)
    except ValueError as exc:
        return [str(exc)]
    passing_rows = {
        str(record.get("row", "")).strip()
        for record in records
        if record.get("exit_code") == 0
    }
    errors: list[str] = []
    for issue_id in gated_rows:
        if issue_id not in passing_rows:
            errors.append(
                f"{issue_id}: Dev_Status=DONE requires a passing evidence record in {path} "
                "(record one with record_test_evidence.py) or --manual-evidence/--skip-evidence --reason"
            )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Update status fields in a issue CSV.")
    parser.add_argument("issue_csv", help="Path to the issue CSV file.")
    parser.add_argument("--id", help="Issue ID to update for the single-field mode.")
    parser.add_argument("--field", choices=sorted(STATUS_FIELDS), help="Status field to update for the single-field mode.")
    parser.add_argument("--status", choices=sorted(ALLOWED_STATUS), help="New status value for the single-field mode.")
    parser.add_argument(
        "--set",
        dest="set_values",
        action="append",
        default=[],
        help="Batch update in ISSUE_ID:FIELD=STATUS form. May be repeated.",
    )
    parser.add_argument(
        "--done-row",
        action="append",
        default=[],
        help="Mark Dev_Status, Review1_Status, and Regression_Status as DONE for the issue ID. May be repeated.",
    )
    parser.add_argument(
        "--start-parallel",
        action="append",
        default=[],
        help="Mark multiple issue IDs as Dev_Status=DOING after batch safety validation. Use A1|A2 or A1,A2.",
    )
    parser.add_argument("--note", help="Optional note appended to the 'Free notes' Notes field of updated rows.")
    parser.add_argument("--actor", default="main-session", help="Actor recorded in the event log.")
    parser.add_argument("--force", action="store_true", help="Allow non-forward status transitions. Requires --reason.")
    parser.add_argument(
        "--force-parallel",
        action="store_true",
        help="Start a parallel batch even when batch safety validation fails. Requires --reason.",
    )
    parser.add_argument("--reason", help="Reason recorded in the event log for --force, --force-parallel, or --skip-evidence.")
    parser.add_argument("--evidence", help="Evidence JSONL path for the Dev_Status=DONE gate. Defaults under tmp/dev-artifacts.")
    parser.add_argument(
        "--manual-evidence",
        dest="manual_evidence",
        help="Repeatable manual verification steps and result, satisfying the DONE evidence gate.",
    )
    parser.add_argument(
        "--skip-evidence",
        dest="skip_evidence",
        action="store_true",
        help="Skip the DONE evidence gate. Requires --reason with a concrete blocker.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print the updated CSV without writing it.")
    args = parser.parse_args()

    path = Path(args.issue_csv)
    if not path.exists():
        return fail(f"file not found: {path}")
    if args.force and not args.reason:
        return fail("--force requires --reason")
    if args.force_parallel and not args.reason:
        return fail("--force-parallel requires --reason")
    if args.skip_evidence and not args.reason:
        return fail("--skip-evidence requires --reason")
    if args.note:
        note_error = validate_note_text(args.note)
        if note_error:
            return fail(note_error)
    if args.manual_evidence and contains_cjk(args.manual_evidence):
        return fail("--manual-evidence must be English")

    updates: list[tuple[str, str, str]] = []
    if args.id or args.field or args.status:
        if not (args.id and args.field and args.status):
            return fail("single-field mode requires --id, --field, and --status together")
        updates.append((args.id.strip(), args.field, args.status))

    try:
        for expression in args.set_values:
            updates.append(parse_set_expression(expression))
    except ValueError as exc:
        return fail(str(exc))

    for issue_id in args.done_row:
        clean_id = issue_id.strip()
        if not clean_id:
            return fail("--done-row issue ID cannot be empty")
        updates.extend(
            [
                (clean_id, "Dev_Status", "DONE"),
                (clean_id, "Review1_Status", "DONE"),
                (clean_id, "Regression_Status", "DONE"),
            ]
        )

    parallel_ids: list[str] = []
    for expression in args.start_parallel:
        for issue_id in split_pipe(expression.replace(",", "|")):
            parallel_ids.append(issue_id)
            updates.append((issue_id, "Dev_Status", "DOING"))

    if not updates:
        return fail("provide --id/--field/--status, --set, --done-row, or --start-parallel")

    try:
        with file_lock(path):
            before = path.read_text(encoding="utf-8")
            errors = validate_issues_csv_content(before)
            if errors:
                for error in errors:
                    print(f"error: existing CSV invalid: {error}", file=sys.stderr)
                return 1

            try:
                rows = read_csv(path)
            except ValueError as exc:
                return fail(str(exc))

            if parallel_ids and not args.force_parallel:
                rows_by_id = {row["ID"].strip(): row for row in rows}
                classifications = [classify_row(row, rows_by_id) for row in rows]
                batch_errors = validate_parallel_batch(parallel_ids, classifications, rows_by_id)
                if batch_errors:
                    for error in batch_errors:
                        print(f"error: unsafe parallel batch: {error}", file=sys.stderr)
                    print("error: pass --force-parallel --reason to override", file=sys.stderr)
                    return 1

            gate_errors = evidence_gate_errors(
                rows,
                updates,
                issue_csv=path,
                evidence_path=Path(args.evidence) if args.evidence else None,
                manual_evidence=args.manual_evidence,
                skip_evidence=args.skip_evidence,
            )
            if gate_errors:
                for error in gate_errors:
                    print(f"error: {error}", file=sys.stderr)
                return 1

            try:
                events = apply_updates(rows, updates, args.note, force=args.force)
            except (KeyError, ValueError) as exc:
                message = exc.args[0] if exc.args else str(exc)
                return fail(str(message))

            updated = write_csv_text(rows)
            errors = validate_issues_csv_content(updated)
            if errors:
                for error in errors:
                    print(f"error: updated CSV invalid: {error}", file=sys.stderr)
                return 1

            if args.dry_run:
                print(updated, end="")
                return 0

            atomic_write_text(path, updated)
            timestamp = now_iso()
            for event in events:
                event.update(
                    {
                        "ts": timestamp,
                        "issue_csv": str(path),
                        "actor": args.actor,
                        "note": args.note or "",
                        "reason": args.reason or "",
                        "manual_evidence": args.manual_evidence or "",
                        "skipped_evidence": bool(args.skip_evidence),
                    }
                )
            append_events(events_path_for(path), events)
    except TimeoutError as exc:
        return fail(str(exc))

    if len(updates) == 1:
        issue_id, field, status = updates[0]
        print(f"{path}: {issue_id} {field}={status}")
    else:
        print(f"{path}: applied {len(updates)} status updates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
