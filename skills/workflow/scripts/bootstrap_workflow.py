#!/usr/bin/env python3
"""Bootstrap a workflow plan and matching issue CSV."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from create_issues_csv import issue_filename_from_plan, render_scope_template, scope_choices
from profile import load_profile
from plan_utils import (
    CURRENT_WORKFLOW_SCHEMA,
    build_plan_filename,
    contains_cjk,
    create_exclusive,
    format_yaml_value,
    get_assets_dir,
    get_issues_dir,
    get_plans_dir,
    get_repo_root,
    now_iso,
    now_timestamp,
    replace_placeholders,
    slugify,
    validate_slug,
)
from validate_issues_csv import validate_issues_csv_content

ALLOWED_COMPLEXITY = {"simple", "medium", "complex"}
ALLOWED_WORKFLOW_MODES = {"fast", "standard", "prd-strict"}
def default_complexity_for_scope(scope: str) -> str:
    """Scopes spanning more paths default to broader planning."""
    try:
        paths = load_profile().scope(scope).get("paths") or []
    except Exception:
        return "medium"
    return "complex" if len(paths) > 2 else "medium"
# prd-strict is never auto-selected; it requires an explicit --workflow-mode.
DEFAULT_MODE_BY_COMPLEXITY = {
    "simple": "fast",
    "medium": "standard",
    "complex": "standard",
}
TEMPLATE_BY_MODE = {
    "fast": "_template-fast.md",
    "standard": "_template-standard.md",
    "prd-strict": "_template-prd-strict.md",
}


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def assert_english(value: str, label: str) -> None:
    if contains_cjk(value):
        raise ValueError(f"{label} contains CJK text; workflow artifacts must be English")


def read_plan_body(plan_body_file: str | None, workflow_mode: str) -> str:
    if plan_body_file:
        body = Path(plan_body_file).read_text(encoding="utf-8")
    else:
        body = (get_assets_dir() / TEMPLATE_BY_MODE[workflow_mode]).read_text(encoding="utf-8")
    body = body.strip()
    if not body:
        raise ValueError("plan body cannot be empty")
    if body.lstrip().startswith("---"):
        raise ValueError("plan body should not include frontmatter")
    assert_english(body, "plan body")
    return body


def read_issue_body(scope: str) -> str:
    body = render_scope_template(scope).strip()
    if not body:
        raise ValueError("issue CSV body cannot be empty")
    assert_english(body, "issue CSV body")
    return body


def replace_first_line(body: str, prefix: str, replacement: str) -> str:
    lines = body.splitlines()
    for index, line in enumerate(lines):
        if line.startswith(prefix):
            lines[index] = replacement
            break
    return "\n".join(lines)


def prefill_plan_body(
    body: str,
    *,
    task: str,
    scope: str,
    workflow_mode: str,
    activation_reason: str,
    mode_selection_reason: str,
    plan_path: Path,
    issue_path: Path,
) -> str:
    body = body.replace("# Plan: <short title>", f"# Plan: {task}")
    body = body.replace("- Type: `<profile scope id>`", f"- Type: `{scope}`")
    body = body.replace("- Mode: `fast` | `standard` | `prd-strict`", f"- Mode: `{workflow_mode}`")
    body = replace_first_line(body, "- Activation reason:", f"- Activation reason: {activation_reason}")
    body = replace_first_line(body, "- Mode selection reason:", f"- Mode selection reason: {mode_selection_reason}")
    body = replace_first_line(body, "- Primary user request:", f"- Primary user request: {task}")
    body = replace_first_line(body, "- Review iteration:", "- Review iteration: 0.")
    body = replace_first_line(body, "- Average score:", "- Average score: 0/10.")
    body = replace_first_line(
        body,
        "- Rubric gate failures:",
        "- Rubric gate failures: draft plan must be completed and scored before execution.",
    )
    body = replace_first_line(body, "- Required revisions:", "- Required revisions: Fill all plan gates before execution.")
    body = replace_first_line(body, "- Revisions applied:", "- Revisions applied: none yet.")
    body = replace_first_line(body, "- Final average score:", "- Final average score: 0/10.")
    body = replace_first_line(body, "- Issue CSV gate:", "- Issue CSV gate: draft")
    body = replace_first_line(body, "- Plan path:", f"- Plan path: `{plan_path}`")
    body = replace_first_line(body, "- Issue CSV path:", f"- Issue CSV path: `{issue_path}`")
    body = replace_first_line(
        body,
        "- Resume instructions:",
        "- Resume instructions: Fill and validate the plan before executing the issue CSV.",
    )
    return body


def build_plan_text(
    *,
    task: str,
    complexity: str,
    body: str,
    created_at: str,
) -> str:
    frontmatter = (
        "---\n"
        f"mode: {format_yaml_value('plan')}\n"
        f"task: {format_yaml_value(task)}\n"
        f"created_at: {format_yaml_value(created_at)}\n"
        f"complexity: {format_yaml_value(complexity)}\n"
        f"workflow_schema: {format_yaml_value(CURRENT_WORKFLOW_SCHEMA)}\n"
        "---\n\n"
    )
    return frontmatter + body.strip() + "\n"


def ensure_writable(paths: list[Path], overwrite: bool) -> None:
    existing = [path for path in paths if path.exists()]
    if existing and not overwrite:
        formatted = ", ".join(str(path) for path in existing)
        raise FileExistsError(f"output already exists: {formatted}. Use --overwrite to replace")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a matching workflow plan and issue CSV from scope templates."
    )
    parser.add_argument("--task", required=True, help="English one-line task title.")
    parser.add_argument("--scope", required=True, choices=scope_choices() or None, help="Profile scope id.")
    parser.add_argument(
        "--complexity",
        choices=sorted(ALLOWED_COMPLEXITY),
        help="Plan complexity. Defaults from --scope.",
    )
    parser.add_argument(
        "--workflow-mode",
        choices=sorted(ALLOWED_WORKFLOW_MODES),
        help="Workflow mode. Defaults from complexity.",
    )
    parser.add_argument("--slug", help="Optional slug override for plan and issue filenames.")
    parser.add_argument("--timestamp", help="Override timestamp in YYYY-MM-DD_HH-mm-ss format.")
    parser.add_argument("--created-at", dest="created_at", help="Override created_at frontmatter in ISO8601 format.")
    parser.add_argument("--plan-body-file", help="Optional markdown body without frontmatter.")
    parser.add_argument("--activation-reason", help="Plan activation reason to prefill.")
    parser.add_argument("--mode-selection-reason", help="Mode selection reason to prefill.")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite the generated files if they already exist.")
    parser.add_argument(
        "--skip-issue-validation",
        action="store_true",
        help="Write the issue CSV without validating it first. Use only while editing templates.",
    )
    args = parser.parse_args()

    try:
        task = args.task.strip()
        if not task or "\n" in task:
            raise ValueError("task must be a single English line")
        assert_english(task, "task")

        complexity = args.complexity or default_complexity_for_scope(args.scope)
        workflow_mode = args.workflow_mode or DEFAULT_MODE_BY_COMPLEXITY[complexity]
        slug = args.slug.strip() if args.slug else slugify(task)
        validate_slug(slug)

        timestamp = args.timestamp.strip() if args.timestamp else now_timestamp()
        filename = build_plan_filename(timestamp, slug)
        created_at = args.created_at.strip() if args.created_at else now_iso()
        repo_root = get_repo_root()
        plan_path = get_plans_dir() / filename
        issue_path = get_issues_dir() / issue_filename_from_plan(plan_path)

        activation_reason = args.activation_reason or f"Workflow bootstrap for {args.scope} scope."
        mode_selection_reason = args.mode_selection_reason or (
            f"{complexity} complexity maps to {workflow_mode} mode for this bootstrap."
        )
        assert_english(activation_reason, "activation reason")
        assert_english(mode_selection_reason, "mode selection reason")

        plan_body = read_plan_body(args.plan_body_file, workflow_mode)
        plan_body = replace_placeholders(plan_body, timestamp, slug)
        plan_body = prefill_plan_body(
            plan_body,
            task=task,
            scope=args.scope,
            workflow_mode=workflow_mode,
            activation_reason=activation_reason,
            mode_selection_reason=mode_selection_reason,
            plan_path=plan_path.relative_to(repo_root) if plan_path.is_relative_to(repo_root) else plan_path,
            issue_path=issue_path.relative_to(repo_root) if issue_path.is_relative_to(repo_root) else issue_path,
        )
        issue_body = read_issue_body(args.scope)

        if not args.skip_issue_validation:
            draft_only = ("unresolved placeholder", "file path does not exist")
            errors = validate_issues_csv_content(issue_body)
            blocking = [e for e in errors if not any(hint in e for hint in draft_only)]
            for error in errors:
                if error not in blocking:
                    print(f"note: fill before execution: {error}", file=sys.stderr)
            if blocking:
                for error in blocking:
                    print(f"error: invalid issue CSV template: {error}", file=sys.stderr)
                return 1

        if args.overwrite:
            for path in (plan_path, issue_path):
                if path.exists():
                    path.unlink()
        ensure_writable([plan_path, issue_path], args.overwrite)
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        issue_path.parent.mkdir(parents=True, exist_ok=True)
        create_exclusive(
            plan_path,
            build_plan_text(task=task, complexity=complexity, body=plan_body, created_at=created_at),
        )
        try:
            create_exclusive(issue_path, issue_body + "\n")
        except FileExistsError:
            plan_path.unlink()
            raise
    except FileExistsError as exc:
        return fail(f"{exc}. Retry with --timestamp/--slug or use --overwrite")
    except ValueError as exc:
        return fail(str(exc))

    print(f"Created plan: {plan_path}")
    print(f"Created issues: {issue_path}")
    print(f"Workflow mode: {workflow_mode} (override with --workflow-mode; prd-strict is never auto-selected)")
    print()
    print("Next steps:")
    script_dir = get_assets_dir().parent / "scripts"
    python = load_profile().python_executable()
    print(f"- Fill and validate the plan: {python} {script_dir / 'validate_plan.py'} {plan_path}")
    print(f"- Execute the issue CSV continuously: {issue_path}")
    print(
        f"- Run workflow checks when ready: {python} {script_dir / 'workflow_check.py'} "
        f"--plan {plan_path} --issues {issue_path} --all-csv-templates"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
