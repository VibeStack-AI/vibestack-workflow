#!/usr/bin/env python3
"""Lint filled workflow plans for concrete, non-theatrical evidence."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from validate_plan import clean_mode, label_value, strip_frontmatter

GENERIC_VALUES = {
    "",
    "n/a",
    "na",
    "none",
    "not applicable",
    "not needed",
    "todo",
    "tbd",
    "unknown",
    "same as above",
    "see above",
}
PRODUCT_LABELS = [
    "User problem",
    "Target user/admin/operator context",
    "Primary journey",
    "Product value",
    "Simplicity boundary",
    "UX states and recovery paths",
    "Design tradeoffs",
    "Non-goals",
    "Success evidence",
]
FACT_LABELS = [
    "Entrypoints inspected",
    "Routes/services/components inspected",
    "Existing tests inspected",
    "Contracts to preserve",
]
REASON_WORDS = (
    "because",
    "blocked",
    "blocker",
    "out of scope",
    "not applicable",
    "no runtime",
    "no ui",
    "no application",
    "credential",
    "environment",
    "manual",
    "n/a for",
)
PATH_OR_COMMAND_RE = re.compile(
    r"(`[^`]+`|(?:^|[\s,])(?:AGENTS\.md|\.codex/|backend/|frontend/|frontend-backoffice/|scripts/|docs/|content/|docker-compose|[A-Za-z0-9_.-]+\.(?:py|md|tsx?|jsx?|json|yml|yaml|sh|csv)))"
)
RUBRIC_EVIDENCE_RE = re.compile(
    r"^\s*-\s+(?P<label>[^:\n]+):\s*\d+(?:\.\d+)?/10\s+-\s+evidence:\s*(?P<evidence>.*)$",
    re.MULTILINE,
)


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def normalize(value: str | None) -> str:
    return (value or "").strip().lower().rstrip(".")


def word_count(value: str) -> int:
    return len(re.findall(r"[A-Za-z0-9_./-]+", value))


def is_generic(value: str | None) -> bool:
    clean = normalize(value)
    return clean in GENERIC_VALUES


def has_concrete_anchor(value: str) -> bool:
    """Require a real path, command, or backticked identifier; bare quality
    words like 'test' or 'check' alone are too easy to satisfy."""
    return bool(PATH_OR_COMMAND_RE.search(value))


def has_reason(value: str) -> bool:
    lower = value.lower()
    return any(word in lower for word in REASON_WORDS)


def mode_from_body(body: str) -> str:
    return clean_mode(label_value(body, "Mode")) or "standard"


def validate_product_judgment(body: str, mode: str) -> list[str]:
    if mode == "fast":
        return []

    errors: list[str] = []
    for label in PRODUCT_LABELS:
        value = label_value(body, label)
        if is_generic(value):
            errors.append(f"{label} must contain concrete product reasoning, not a generic placeholder")
            continue
        if word_count(value or "") < 6:
            errors.append(f"{label} is too terse to prove product judgment")

    success = label_value(body, "Success evidence") or ""
    if success and not has_concrete_anchor(success):
        errors.append(
            "Success evidence must name an observable check, command, file, or screenshot "
            "(backticked command or concrete path), not generic quality words"
        )
    return errors


def validate_current_state_facts(body: str) -> list[str]:
    errors: list[str] = []
    fact_values = {label: label_value(body, label) or "" for label in FACT_LABELS}
    concrete_fact_count = sum(1 for value in fact_values.values() if PATH_OR_COMMAND_RE.search(value))
    if concrete_fact_count < 2:
        errors.append("Current-State Facts must name at least two concrete files, paths, commands, or tests inspected")

    for label, value in fact_values.items():
        if is_generic(value):
            errors.append(f"{label} must be filled with a concrete fact or a scoped not-applicable reason")
    return errors


def validate_revision_evidence(body: str, mode: str) -> list[str]:
    if mode == "fast":
        return []

    errors: list[str] = []
    required = label_value(body, "Required revisions") or ""
    applied = label_value(body, "Revisions applied") or ""
    if is_generic(required):
        errors.append("Required revisions must explain whether revision was needed and why")
    if is_generic(applied):
        errors.append("Revisions applied must name the actual plan change or why no revision was needed")
    if normalize(required).startswith("none") and normalize(applied).startswith("none"):
        errors.append("Required revisions and Revisions applied cannot both be empty 'none' statements")
    return errors


def validate_skipped_checks(body: str) -> list[str]:
    value = label_value(body, "Skipped checks and concrete blockers") or ""
    if is_generic(value):
        return ["Skipped checks and concrete blockers must record a concrete reason or state that no checks were skipped"]
    if not has_reason(value):
        return ["Skipped checks and concrete blockers must include a concrete reason such as because, out of scope, blocker, or environment"]
    return []


def validate_rubric_evidence(body: str, mode: str) -> list[str]:
    if mode == "fast":
        return []

    errors: list[str] = []
    for match in RUBRIC_EVIDENCE_RE.finditer(body):
        label = match.group("label").strip()
        evidence = match.group("evidence").strip()
        if is_generic(evidence):
            errors.append(f"Rubric evidence for {label} is generic")
        elif word_count(evidence) < 5:
            errors.append(f"Rubric evidence for {label} is too terse")
        elif not has_concrete_anchor(evidence):
            errors.append(
                f"Rubric evidence for {label} must name a concrete file, command, or backticked "
                "identifier, not generic quality words"
            )
    return errors


def lint_plan_content(content: str) -> list[str]:
    body = strip_frontmatter(content)
    mode = mode_from_body(body)
    errors: list[str] = []
    errors.extend(validate_product_judgment(body, mode))
    errors.extend(validate_current_state_facts(body))
    errors.extend(validate_revision_evidence(body, mode))
    errors.extend(validate_skipped_checks(body))
    errors.extend(validate_rubric_evidence(body, mode))
    return errors


def lint_plan(path: Path) -> list[str]:
    if not path.exists():
        return [f"file not found: {path}"]
    return lint_plan_content(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint a filled workflow plan for concrete evidence.")
    parser.add_argument("plan_path", help="Path to a filled workflow plan markdown file.")
    args = parser.parse_args()

    errors = lint_plan(Path(args.plan_path))
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"plan quality lint passed: {args.plan_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
