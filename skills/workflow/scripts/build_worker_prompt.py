#!/usr/bin/env python3
"""Build a bounded worker prompt from a issue CSV row."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from plan_utils import get_repo_root, parse_notes_fields, read_csv_records, split_pipe
from validate_issues_csv import REQUIRED_COLUMNS, validate_issues_csv

REPO_ROOT = get_repo_root(Path(__file__))
# Resolved from this file so the skill works from any install location.
PERSONA_PACKS_PATH = Path(__file__).resolve().parents[1] / "references" / "persona-packs.md"
PERSONA_SECTION_LABEL_RE = re.compile(r"^(?P<label>[A-Z][A-Za-z0-9 /-]+):$")
COMPACT_PERSONA_LABELS = ("Focus", "Required context", "Completion checks")


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def read_rows(path: Path) -> list[dict[str, str]]:
    return read_csv_records(path, REQUIRED_COLUMNS)


def parse_notes(notes: str) -> dict[str, str]:
    return parse_notes_fields(notes)


def split_packs(value: str) -> list[str]:
    return split_pipe(value)


def trim_blank_edges(lines: list[str]) -> list[str]:
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def compact_persona_pack_text(name: str, full_text: str) -> str:
    lines = full_text.splitlines()
    if not lines:
        return f"### `{name}`\nPack text not found."

    heading = lines[0]
    intro: list[str] = []
    sections: dict[str, list[str]] = {}
    current_label: str | None = None

    for line in lines[1:]:
        stripped = line.strip()
        label_match = PERSONA_SECTION_LABEL_RE.match(stripped)
        if label_match:
            current_label = label_match.group("label")
            sections[current_label] = [line]
            continue
        if current_label:
            sections[current_label].append(line)
        elif stripped and not intro:
            intro.append(line)

    compact_lines = [heading, "", "Compact persona guidance:"]
    compact_lines.extend(["", *intro] if intro else [])
    matched = False
    for label in COMPACT_PERSONA_LABELS:
        section_lines = trim_blank_edges(sections.get(label, []).copy())
        if not section_lines:
            continue
        matched = True
        compact_lines.extend(["", *section_lines])

    if not matched:
        fallback = trim_blank_edges(lines[:18])
        return "\n".join(fallback).strip()
    return "\n".join(compact_lines).strip()


def extract_persona_pack_text(pack_names: list[str], *, compact: bool) -> dict[str, str]:
    if not PERSONA_PACKS_PATH.exists():
        return {}
    text = PERSONA_PACKS_PATH.read_text(encoding="utf-8")
    sections: dict[str, str] = {}
    for name in pack_names:
        pattern = re.compile(
            rf"^### `{re.escape(name)}`\s*\n(?P<body>.*?)(?=^### `|^## |\Z)",
            re.MULTILINE | re.DOTALL,
        )
        match = pattern.search(text)
        if match:
            full_text = f"### `{name}`\n" + match.group("body").strip()
            sections[name] = compact_persona_pack_text(name, full_text) if compact else full_text
    return sections


def row_by_id(rows: list[dict[str, str]], issue_id: str) -> dict[str, str] | None:
    for row in rows:
        if row["ID"].strip() == issue_id:
            return row
    return None


def build_prompt(row: dict[str, str], notes: dict[str, str], persona_text: dict[str, str], persona_mode: str) -> str:
    packs = split_packs(
        notes.get("Persona packs")
        or notes.get("Role owner")
        or notes.get("Review personas")
        or "validation-reviewer"
    )
    warning = ""
    if notes.get("Delegation", "").lower().startswith("main-session"):
        warning = (
            "\nDelegation warning: this row is marked for main-session ownership. "
            "Use a worker only for bounded review or evidence collection, not final integration.\n"
        )

    persona_block = "\n\n".join(persona_text.get(pack, f"### `{pack}`\nPack text not found.") for pack in packs)
    return f"""You are a bounded workflow worker.

Issue row:
- ID: {row['ID']}
- Title: {row['Title']}
- Description: {row['Description']}
- Acceptance: {row['Acceptance']}
- Test method: {row['Test_Method']}
- Files: {row['Files']}
- Dependencies: {row['Dependencies']}

Traceability and evidence contract:
- Requirements: {notes.get('Requirements', 'missing')}
- Figma: {notes.get('Figma', 'missing')}
- Role owner: {notes.get('Role owner', 'missing')}
- Review personas: {notes.get('Review personas', 'missing')}
- Delegation: {notes.get('Delegation', 'missing')}
- Acceptance evidence: {notes.get('Acceptance evidence', 'missing')}
- Worker evidence: {notes.get('Worker evidence', 'missing')}
- Score source: {notes.get('Score source', 'missing')}
{warning}
Persona pack text ({persona_mode} mode):
{persona_block}

Worker rules:
- Stay inside the row boundary and declared files unless discovery proves the row metadata is incomplete.
- Do not run git commit, git push, git reset, destructive filesystem commands, production API calls, or credential access.
- Do not ask the user questions. Report blockers for main-session resolution.
- Prefer read-only reconnaissance or focused implementation exactly matching the row.
- Run only the row's test method or a narrower safe check unless the prompt explicitly asks for more.
- Treat host repository rules as higher priority than persona guidance.

Required completion response:
- Worker name:
- Issue row:
- Persona packs used:
- Files inspected:
- Files changed:
- Commands run:
- Results:
- Blockers or deviations:
- Residual risk:
- Recommended main-session verification:
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a bounded worker prompt from an issue CSV row.")
    parser.add_argument("issue_csv", help="Issue CSV file.")
    parser.add_argument("--id", required=True, help="Issue row ID.")
    parser.add_argument("--no-validate", action="store_true", help="Skip issue CSV validation before prompt generation.")
    parser.add_argument(
        "--full-persona",
        action="store_true",
        help="Embed full persona pack sections instead of compact worker guidance.",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print prompt size and persona pack summary instead of the full worker prompt.",
    )
    args = parser.parse_args()

    path = Path(args.issue_csv)
    if not path.exists():
        return fail(f"issue CSV not found: {path}")
    if not args.no_validate:
        errors = validate_issues_csv(path)
        if errors:
            for error in errors:
                print(f"error: invalid issue CSV: {error}", file=sys.stderr)
            return 1

    try:
        rows = read_rows(path)
    except ValueError as exc:
        return fail(str(exc))

    row = row_by_id(rows, args.id)
    if row is None:
        return fail(f"issue row not found: {args.id}")

    notes = parse_notes(row["Notes"])
    packs = split_packs(
        notes.get("Persona packs")
        or notes.get("Role owner")
        or notes.get("Review personas")
        or "validation-reviewer"
    )
    persona_mode = "full" if args.full_persona else "compact"
    persona_text = extract_persona_pack_text(packs, compact=not args.full_persona)
    prompt = build_prompt(row, notes, persona_text, persona_mode)
    if args.summary:
        print(f"worker prompt summary: mode={persona_mode} bytes={len(prompt.encode('utf-8'))} packs={','.join(packs) or 'none'}")
        return 0
    print(prompt, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
