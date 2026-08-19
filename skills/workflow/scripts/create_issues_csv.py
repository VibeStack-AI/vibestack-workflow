#!/usr/bin/env python3
"""Create a repo-local issue CSV under ./issues for an approved plan."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from plan_utils import create_exclusive, get_assets_dir, get_issues_dir, validate_plan_filename
from profile import load_profile
from validate_issues_csv import validate_issues_csv_content

SCOPE_TEMPLATE_FILE = "_scope-template.csv"

# Domain hints used only when a scope declares no personas that imply one.
PERSONA_DOMAIN_HINTS = {
    "service-layer": "api",
    "api-contract": "api",
    "security-auth": "auth",
    "migration-data": "data-model",
    "system-integrator": "shared-service",
}


def scope_choices() -> list[str]:
    try:
        return sorted(load_profile().scope_ids())
    except Exception:
        return []


def infer_domains(scope: dict, declared: set[str]) -> str:
    domains = {
        PERSONA_DOMAIN_HINTS[pack]
        for pack in scope.get("personas") or []
        if PERSONA_DOMAIN_HINTS.get(pack) in declared
    }
    return "|".join(sorted(domains)) or "none"


def render_scope_template(scope_id: str) -> str:
    """Render the single scope template using the project's own profile."""
    profile = load_profile()
    scope = profile.scope(scope_id)
    focused = profile.verify_command(scope_id, "focused")
    broad = profile.verify_command(scope_id, "broad") or focused
    if not focused:
        focused = "manual: record exact steps, expected result, and why no automated check exists"
    if not broad:
        broad = focused
    packs = scope.get("personas") or ["validation-reviewer"]
    declared = profile.contract_domains()
    text = (get_assets_dir() / SCOPE_TEMPLATE_FILE).read_text(encoding="utf-8")
    return (
        text.replace("{{SCOPE}}", scope_id)
        .replace("{{SCOPE_PATHS}}", " | ".join(str(item) for item in (scope.get("paths") or ["."])))
        .replace("{{VERIFY_FOCUSED}}", focused)
        .replace("{{VERIFY_BROAD}}", broad)
        .replace("{{PRIMARY_PERSONA}}", str(packs[0]))
        .replace("{{PERSONA_PACKS}}", "|".join(str(pack) for pack in packs))
        .replace("{{CONTRACT_DOMAINS}}", infer_domains(scope, declared))
    )


def issue_filename_from_plan(plan_path: Path) -> str:
    validate_plan_filename(plan_path.name)
    return f"{plan_path.stem}.csv"


def read_body(args: argparse.Namespace) -> str | None:
    if args.scope:
        return render_scope_template(args.scope)
    if args.template:
        return (get_assets_dir() / "_template.csv").read_text(encoding="utf-8")
    if args.body_file:
        return Path(args.body_file).read_text(encoding="utf-8")
    if not sys.stdin.isatty():
        return sys.stdin.read()
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an issue CSV under ./issues for a plan.")
    parser.add_argument("--plan", required=True, help="Path to the approved plan file.")
    parser.add_argument("--body-file", help="Path to prepared CSV content.")
    parser.add_argument("--template", action="store_true", help="Use the bundled CSV example template.")
    parser.add_argument(
        "--scope",
        choices=scope_choices() or None,
        help="Render the bundled issue CSV template for a profile scope.",
    )
    parser.add_argument("--overwrite", action="store_true", help="Overwrite the CSV if it already exists.")
    args = parser.parse_args()

    if args.scope and args.body_file:
        raise SystemExit("Use either --scope or --body-file, not both.")

    plan_path = Path(args.plan)
    if not plan_path.exists():
        raise SystemExit(f"Plan not found: {plan_path}")

    body = read_body(args)
    if body is None:
        raise SystemExit("Provide --body-file, stdin, or --template to supply CSV content.")

    body = body.strip()
    if not body:
        raise SystemExit("Issue CSV body cannot be empty.")

    errors = validate_issues_csv_content(body)
    if errors:
        if args.scope:
            draft_only = ("unresolved placeholder", "file path does not exist")
            blocking = [e for e in errors if not any(hint in e for hint in draft_only)]
            for error in errors:
                if error not in blocking:
                    print(f"note: fill before execution: {error}", file=sys.stderr)
            errors = blocking
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        if errors:
            raise SystemExit(1)

    issues_dir = get_issues_dir()
    issues_dir.mkdir(parents=True, exist_ok=True)
    issue_path = issues_dir / issue_filename_from_plan(plan_path)

    if args.overwrite and issue_path.exists():
        issue_path.unlink()
    try:
        create_exclusive(issue_path, body + "\n")
    except FileExistsError:
        raise SystemExit(f"Issue CSV already exists: {issue_path}. Use --overwrite to replace.")
    print(str(issue_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
