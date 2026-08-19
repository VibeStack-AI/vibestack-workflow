#!/usr/bin/env python3
"""Validate that a workflow plan has filled quality gates."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from plan_utils import CURRENT_WORKFLOW_SCHEMA, contains_cjk, unresolved_placeholders

SCORE_RE = re.compile(r"- Total:\s*(\d{1,2})\s*/\s*10\b")
FINAL_AVERAGE_SCORE_RE = re.compile(r"- Final average score:\s*(\d+(?:\.\d+)?)(?:\s*/\s*10)?\b")
PERSONA_SCORE_RE = re.compile(r"^\s*-\s+[^:\n]+:\s*(\d+(?:\.\d+)?)\s*/\s*10\s+-\s+rationale:", re.MULTILINE)
PERSONA_SCORE_LINE_RE = re.compile(r"^\s*-\s+[^:\n]+:\s*\d+(?:\.\d+)?\s*/\s*10\s+-\s+rationale:.*$", re.MULTILINE)
BLOCKING_GAPS_RE = re.compile(r"blocking gaps:\s*(?P<value>.*)$", re.IGNORECASE)
FINAL_PERSONA_SCORES_BLOCK_RE = re.compile(
    r"^- Final persona scores:\s*\n(?P<body>.*?)(?=^- Average score:)",
    re.MULTILINE | re.DOTALL,
)
RUBRIC_BLOCK_RE = re.compile(
    r"^- Rubric scores:[^\n]*\n(?P<body>.*?)(?=^- Final persona scores:)",
    re.MULTILINE | re.DOTALL,
)
RUBRIC_DIMENSIONS = [
    "Requirement coverage",
    "Implementation clarity",
    "Contract safety",
    "Testability",
    "Delegation safety",
    "Rollback recovery",
    "Risk handling",
]
RUBRIC_SCORE_RE = re.compile(
    r"^\s*-\s+(?P<label>[^:\n]+):\s*(?P<score>\d+(?:\.\d+)?)\s*/\s*10\s+-\s+evidence:\s*(?P<evidence>.*)$",
    re.MULTILINE,
)
WORKFLOW_SCHEMA_RE = re.compile(r"^workflow_schema:\s*\"?(?P<value>[0-9]+)\"?\s*$", re.MULTILINE)
SECTION_HEADING_RE = re.compile(r"^## +(?P<title>.+?)\s*$", re.MULTILINE)
VALID_MODES = {"fast", "standard", "prd-strict"}

# Required headings for every mode. Fast plans stay objective and lightweight.
COMMON_REQUIRED_HEADINGS = [
    "## Goal",
    "## Scope Classification",
    "## Workflow Mode",
    "## Requirement Alignment",
    "## Selected Approach",
    "## Current-State Facts",
    "## Issue CSV",
    "## Test Matrix",
    "## Verification Evidence",
    "## Acceptance Checklist",
    "## Risks / Blockers",
    "## Continuation Notes",
]
# Additional headings for standard and prd-strict plans.
STANDARD_REQUIRED_HEADINGS = [
    "## Product Design Judgment",
    "## Persona Requirement Analysis",
    "## Persona Plan Review",
    "## Source Requirement Traceability",
    "## Figma Design Contract",
    "## Alternatives Considered",
    "## Prompt Conflict Resolution",
    "## Optimization Review",
    "## Design Fidelity Acceptance",
]
COMMON_REQUIRED_LABELS = [
    "Pass/fail outcome",
    "Primary user request",
    "Observable success criteria",
    "In scope",
    "Out of scope",
    "Mode",
    "Activation reason",
    "Mode selection reason",
    "Approach",
    "Rationale",
    "Entrypoints inspected",
    "Contracts to preserve",
    "Path",
    "Focused checks",
    "Skipped checks and concrete blockers",
    "Product ambiguity",
    "Plan path",
    "Issue CSV path",
    "Resume instructions",
]
STANDARD_REQUIRED_LABELS = [
    "User problem",
    "Target user/admin/operator context",
    "Primary journey",
    "Product value",
    "Simplicity boundary",
    "UX states and recovery paths",
    "Design tradeoffs",
    "Non-goals",
    "Success evidence",
    "Personas used",
    "Primary persona findings",
    "Advisory persona findings",
    "Hidden constraints or PRD risks",
    "Missing decisions resolved before planning",
    "Verification evidence required by persona",
    "Review iteration",
    "Rubric scores",
    "Average score",
    "Rubric gate failures",
    "Required revisions",
    "Revisions applied",
    "Final average score",
    "Issue CSV gate",
    "Source inventory needed",
    "`R1`",
    "Requirement coverage",
    "Dropped or merged source details",
    "Figma inventory needed",
    "Accepted visual differences",
    "Figma tool blockers",
    "Option 1",
    "Recommended option",
    "Contract impact",
    "Verification impact",
    "Conflicting or ambiguous instructions",
    "Selected interpretation",
    "Requirements affected",
    "Broad checks",
    "Design fidelity checks",
    "KISS findings",
    "DRY findings",
    "YAGNI findings",
    "SOLID findings",
    "Scoped improvements applied",
]
# Labels only required when the plan declares an active Figma inventory.
FIGMA_CONDITIONAL_LABELS = [
    "`F1` source node",
    "`F1` target surface",
    "`F1` required assets",
    "`F1` reference screenshot",
    "`F1` desktop browser check",
    "`F1` mobile browser check",
    "Figma sources checked",
    "Reference screenshots captured",
    "Browser screenshots or checks completed",
    "Asset provenance verified",
    "Accepted mismatches and reasons",
]

# Owning section per ambiguous label so global text matches cannot collide.
SECTION_FOR_LABEL = {
    "Requirement coverage": "Source Requirement Traceability",
    "Mode": "Workflow Mode",
    "Path": "Issue CSV",
    "Approach": "Selected Approach",
    "Rationale": "Selected Approach",
}


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def strip_frontmatter(text: str) -> str:
    if not text.startswith("---\n"):
        return text
    parts = text.split("---\n", 2)
    if len(parts) == 3:
        return parts[2]
    return text


def frontmatter_text(text: str) -> str:
    if not text.startswith("---\n"):
        return ""
    parts = text.split("---\n", 2)
    if len(parts) == 3:
        return parts[1]
    return ""


def split_sections(body: str) -> dict[str, str]:
    """Map '## Heading' titles to their section text."""
    sections: dict[str, str] = {}
    matches = list(SECTION_HEADING_RE.finditer(body))
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        sections[match.group("title").strip()] = body[start:end]
    return sections


def label_value(text: str, label: str) -> str | None:
    pattern = re.compile(rf"^\s*-\s+{re.escape(label)}:\s*(.*)$", re.MULTILINE)
    match = pattern.search(text)
    if not match:
        return None
    return match.group(1).strip()


def scoped_label_value(body: str, sections: dict[str, str], label: str) -> str | None:
    """Resolve a label inside its owning section when one is declared."""
    owner = SECTION_FOR_LABEL.get(label)
    if owner and owner in sections:
        return label_value(sections[owner], label)
    return label_value(body, label)


def clean_mode(value: str | None) -> str:
    if not value:
        return ""
    return value.strip().strip("`").lower()


def required_headings_for_mode(mode: str) -> list[str]:
    if mode == "fast":
        return COMMON_REQUIRED_HEADINGS
    return COMMON_REQUIRED_HEADINGS + STANDARD_REQUIRED_HEADINGS


def required_labels_for_mode(mode: str) -> list[str]:
    if mode == "fast":
        return COMMON_REQUIRED_LABELS
    return COMMON_REQUIRED_LABELS + STANDARD_REQUIRED_LABELS


def requires_persona_review(mode: str) -> bool:
    return mode in {"standard", "prd-strict"}


def normalize_gate_value(value: str) -> str:
    return value.strip().lower().rstrip(".")


def validate_workflow_schema(content: str) -> list[str]:
    match = WORKFLOW_SCHEMA_RE.search(frontmatter_text(content))
    if not match:
        return []
    if int(match.group("value")) > int(CURRENT_WORKFLOW_SCHEMA):
        return [
            f"plan workflow_schema {match.group('value')} is newer than supported schema "
            f"{CURRENT_WORKFLOW_SCHEMA}; upgrade the workflow scripts"
        ]
    return []


def validate_plan_content(content: str) -> list[str]:
    errors: list[str] = []
    errors.extend(validate_workflow_schema(content))
    body = strip_frontmatter(content)
    sections = split_sections(body)
    mode = clean_mode(scoped_label_value(body, sections, "Mode"))
    effective_mode = mode or "standard"

    if contains_cjk(body):
        errors.append("plan contains CJK text; workflow artifacts must be English")
    if mode and mode not in VALID_MODES:
        errors.append(f"plan Mode must be one of {sorted(VALID_MODES)}")

    for heading in required_headings_for_mode(effective_mode):
        if heading not in body:
            errors.append(f"plan is missing required heading: {heading}")

    for placeholder in unresolved_placeholders(body):
        errors.append(f"plan contains unresolved placeholder: {placeholder}")

    if "yes | no" in body:
        errors.append("plan contains unresolved yes/no choice; select one value before validation")

    score_match = SCORE_RE.search(body)
    if not score_match:
        errors.append("plan must include a filled requirement completeness total, for example '- Total: 8/10'")
    elif int(score_match.group(1)) > 10:
        errors.append("requirement completeness total must be between 0 and 10")

    final_average_score_match = FINAL_AVERAGE_SCORE_RE.search(body)
    final_scores_block_match = FINAL_PERSONA_SCORES_BLOCK_RE.search(body)
    final_scores_body = final_scores_block_match.group("body") if final_scores_block_match else ""
    persona_scores = [float(match.group(1)) for match in PERSONA_SCORE_RE.finditer(final_scores_body)]
    rubric_block_match = RUBRIC_BLOCK_RE.search(body)
    rubric_scores: dict[str, float] = {}
    blocking_gap_values: list[str] = []

    if requires_persona_review(effective_mode):
        if not final_average_score_match:
            errors.append("standard and prd-strict plans must include a filled persona final average score")
        elif float(final_average_score_match.group(1)) > 10:
            errors.append("persona final average score must be between 0 and 10")

        if not final_scores_block_match:
            errors.append("standard and prd-strict plans must include final persona score lines before '- Average score:'")
        elif len(persona_scores) < 3:
            errors.append("standard and prd-strict plans must include at least three final persona score lines")

        for score in persona_scores:
            if score < 1 or score > 10:
                errors.append("persona scores must be between 1 and 10")
        for line_match in PERSONA_SCORE_LINE_RE.finditer(final_scores_body):
            gaps_match = BLOCKING_GAPS_RE.search(line_match.group(0))
            if not gaps_match:
                errors.append("each final persona score line must include blocking gaps")
            else:
                blocking_gap_values.append(gaps_match.group("value").strip())
        if persona_scores and final_average_score_match:
            calculated_average = round(sum(persona_scores) / len(persona_scores), 1)
            final_average_score = float(final_average_score_match.group(1))
            if abs(final_average_score - calculated_average) > 0.05:
                errors.append(
                    f"persona final average score must match the rounded average of persona scores ({calculated_average}/10)"
                )

        if not rubric_block_match:
            errors.append("standard and prd-strict plans must include '- Rubric scores:' before '- Final persona scores:'")
        else:
            rubric_body = rubric_block_match.group("body")
            for match in RUBRIC_SCORE_RE.finditer(rubric_body):
                label = match.group("label").strip()
                if label in RUBRIC_DIMENSIONS:
                    rubric_scores[label] = float(match.group("score"))
                    evidence = match.group("evidence").strip()
                    if not evidence:
                        errors.append(f"rubric dimension lacks evidence: {label}")
            for dimension in RUBRIC_DIMENSIONS:
                if dimension not in rubric_scores:
                    errors.append(f"plan must include rubric dimension with score and evidence: {dimension}")
                elif rubric_scores[dimension] > 10:
                    errors.append(f"rubric score must be between 0 and 10: {dimension}")

    figma_needed = normalize_gate_value(scoped_label_value(body, sections, "Figma inventory needed") or "")
    figma_active = figma_needed.startswith("yes")

    required_labels = list(required_labels_for_mode(effective_mode))
    if requires_persona_review(effective_mode) and figma_active:
        required_labels.extend(FIGMA_CONDITIONAL_LABELS)
    for label in required_labels:
        value = scoped_label_value(body, sections, label)
        if value is None:
            errors.append(f"plan is missing required label: {label}")
        elif not value:
            errors.append(f"plan label is not filled: {label}")

    # The objective execution gate: scores are recorded review evidence, but
    # the gate itself is reviewer-noted blocking gaps plus the validator suite.
    issue_csv_gate = normalize_gate_value(scoped_label_value(body, sections, "Issue CSV gate") or "")
    if issue_csv_gate and issue_csv_gate != "passed":
        errors.append("Issue CSV gate must be 'passed' before execution")

    rubric_gate_failures = normalize_gate_value(scoped_label_value(body, sections, "Rubric gate failures") or "")
    if issue_csv_gate == "passed" and rubric_gate_failures not in {"none", "n/a"}:
        errors.append("Rubric gate failures must be none before Issue CSV gate can be passed")
    if issue_csv_gate == "passed":
        for gap_value in blocking_gap_values:
            if normalize_gate_value(gap_value) not in {"none", "n/a", ""}:
                errors.append(
                    "persona blocking gaps must be resolved to none before Issue CSV gate can be passed: "
                    + gap_value
                )

    if figma_active:
        for label in FIGMA_CONDITIONAL_LABELS:
            value = (scoped_label_value(body, sections, label) or "").strip()
            if value.upper() == "N/A":
                errors.append(f"Figma inventory is marked yes but {label} is N/A")

    source_needed = normalize_gate_value(scoped_label_value(body, sections, "Source inventory needed") or "")
    if source_needed.startswith("yes"):
        r1_value = (scoped_label_value(body, sections, "`R1`") or "").strip()
        coverage = (scoped_label_value(body, sections, "Requirement coverage") or "").strip()
        if r1_value.upper() == "N/A":
            errors.append("source inventory is marked yes but `R1` is N/A")
        if coverage.upper() == "N/A":
            errors.append("source inventory is marked yes but Requirement coverage is N/A")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a filled workflow plan.")
    parser.add_argument("plan_path", help="Path to a plan markdown file.")
    args = parser.parse_args()

    path = Path(args.plan_path)
    if not path.exists():
        return fail(f"file not found: {path}")

    errors = validate_plan_content(path.read_text(encoding="utf-8"))
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
