#!/usr/bin/env python3
"""Run a real verification command and append workflow evidence as JSON lines."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from plan_utils import get_repo_root, now_iso, read_csv_records
from validate_issues_csv import REQUIRED_COLUMNS, validate_issues_csv

DEFAULT_TAIL_CHARS = 4000


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def default_evidence_path(issue_csv: Path, repo_root: Path) -> Path:
    return repo_root / "tmp" / "dev-artifacts" / "workflow-evidence" / f"{issue_csv.stem}.jsonl"


def row_exists(issue_csv: Path, issue_id: str) -> bool:
    rows = read_csv_records(issue_csv, REQUIRED_COLUMNS)
    return any(row["ID"].strip() == issue_id for row in rows)


def trim_tail(value: str, limit: int = DEFAULT_TAIL_CHARS) -> str:
    if len(value) <= limit:
        return value
    return value[-limit:]


def append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=True, sort_keys=True) + "\n")


def read_evidence(path: Path) -> list[dict]:
    records: list[dict] = []
    if not path.exists():
        return records
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                records.append(json.loads(stripped))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON evidence: {exc}") from exc
    return records


def summarize_evidence(records: list[dict]) -> dict:
    passed = [record for record in records if record.get("exit_code") == 0]
    failed = [record for record in records if record.get("exit_code") != 0]
    rows = sorted({str(record.get("row", "")).strip() for record in records if record.get("row")})
    latest_by_row_label: dict[str, dict] = {}
    for record in records:
        row = str(record.get("row", "")).strip()
        label = str(record.get("label", "")).strip()
        key = f"{row}:{label}"
        latest_by_row_label[key] = record
    latest_records = list(latest_by_row_label.values())
    latest_passed = [record for record in latest_records if record.get("exit_code") == 0]
    latest_failed = [record for record in latest_records if record.get("exit_code") != 0]
    return {
        "count": len(records),
        "passed": len(passed),
        "failed": len(failed),
        "latest_count": len(latest_records),
        "latest_passed": len(latest_passed),
        "latest_failed": len(latest_failed),
        "rows": rows,
    }


def run_and_record(
    issue_csv: Path,
    issue_id: str,
    label: str,
    command: list[str],
    *,
    output_path: Path | None = None,
    cwd: Path | None = None,
    tail_chars: int = DEFAULT_TAIL_CHARS,
) -> tuple[int, dict, Path]:
    repo_root = get_repo_root(Path(__file__))
    csv_errors = validate_issues_csv(issue_csv)
    if csv_errors:
        raise ValueError("invalid issue CSV: " + "; ".join(csv_errors))
    if not row_exists(issue_csv, issue_id):
        raise ValueError(f"row not found: {issue_id}")
    if not command:
        raise ValueError("verification command is empty")

    output_path = output_path or default_evidence_path(issue_csv, repo_root)
    cwd = cwd or repo_root
    started_at = now_iso()
    started = time.monotonic()
    result = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    duration_seconds = round(time.monotonic() - started, 3)
    record = {
        "recorded_at": now_iso(),
        "started_at": started_at,
        "duration_seconds": duration_seconds,
        "issue_csv": str(issue_csv),
        "row": issue_id,
        "label": label,
        "cwd": str(cwd),
        "command": command,
        "exit_code": result.returncode,
        "stdout_tail": trim_tail(result.stdout or "", tail_chars),
        "stderr_tail": trim_tail(result.stderr or "", tail_chars),
    }
    append_jsonl(output_path, record)
    return result.returncode, record, output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a verification command and record workflow evidence.")
    parser.add_argument("--issues", required=True, help="Issue CSV file.")
    parser.add_argument("--row", required=True, help="Issue row ID this command verifies.")
    parser.add_argument("--label", required=True, help="Short evidence label such as pytest or frontend-build.")
    parser.add_argument("--output", help="Evidence JSONL output path. Defaults under tmp/dev-artifacts/workflow-evidence.")
    parser.add_argument("--cwd", help="Command working directory. Defaults to the repository root.")
    parser.add_argument("--tail-chars", type=int, default=DEFAULT_TAIL_CHARS, help="Characters of stdout/stderr tail to store.")
    parser.add_argument("--allow-failure", action="store_true", help="Return zero even when the command fails.")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Command to run after --.")
    args = parser.parse_args()

    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]

    try:
        exit_code, record, output_path = run_and_record(
            Path(args.issues),
            args.row,
            args.label,
            command,
            output_path=Path(args.output) if args.output else None,
            cwd=Path(args.cwd) if args.cwd else None,
            tail_chars=args.tail_chars,
        )
    except ValueError as exc:
        return fail(str(exc))

    print("Test evidence recorded")
    print(f"- output: {output_path}")
    print(f"- row: {record['row']}")
    print(f"- label: {record['label']}")
    print(f"- exit code: {record['exit_code']}")
    return 0 if args.allow_failure else exit_code


if __name__ == "__main__":
    raise SystemExit(main())
