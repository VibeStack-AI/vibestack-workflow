#!/usr/bin/env python3
"""Run workflow validation checks from one command."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from plan_utils import get_repo_root

SKILL_DIR = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = SKILL_DIR.parents[1]
REPO_ROOT = get_repo_root(Path(__file__))


def run(command: list[str], *, label: str) -> tuple[str, int]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    print(f"==> {label}")
    print(" ".join(command))
    result = subprocess.run(command, cwd=REPO_ROOT, env=env, text=True, check=False)
    print()
    return label, result.returncode


def check_generated_files() -> tuple[str, int]:
    print("==> generated-file check")
    roots = [SKILL_DIR, PACKAGE_ROOT / "skills"]
    found: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for pattern in ("__pycache__", "*.pyc"):
            found.extend(root.rglob(pattern))
    if found:
        for path in found:
            print(path)
        print()
        return "generated-file check", 1
    print("no generated Python cache files found\n")
    return "generated-file check", 0


def check_english() -> tuple[str, int]:
    print("==> artifact language check")
    from profile import load_profile

    if not load_profile().requires_english_artifacts():
        print("profile allows non-English artifacts; check skipped\n")
        return "artifact language check", 0
    if shutil.which("rg") is None:
        print("rg not found; check skipped\n")
        return "artifact language check", 0
    command = ["rg", "-n", "[\\p{Han}]", str(SKILL_DIR)]
    result = subprocess.run(command, cwd=REPO_ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode == 0:
        print(result.stdout)
        return "artifact language check", 1
    if result.returncode > 1:
        print(result.stderr)
        return "artifact language check", result.returncode
    print("no non-English text found in workflow files\n")
    return "artifact language check", 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run workflow validation checks.")
    parser.add_argument("--plan", help="Filled plan markdown to validate.")
    parser.add_argument("--issues", help="Issue CSV to validate.")
    parser.add_argument("--preflight", action="store_true", help="Run workflow_preflight.py when --plan and --issues are provided.")
    parser.add_argument("--batch", help="Optional proposed parallel batch for preflight, such as A1|A2.")
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help="Allow product/source dirty git worktree changes during preflight.",
    )
    parser.add_argument("--evidence", help="Optional JSONL test evidence file for workflow_report.py.")
    parser.add_argument("--all-csv-templates", action="store_true", help="Validate every bundled CSV template.")
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Skip validate_workflow.py, whose smoke suite spawns many subprocesses.",
    )
    parser.add_argument("--self-test", action="store_true", help="Validate the profile and print the stack detection report.")
    parser.add_argument("--require-complete", action="store_true", help="Require the provided issue CSV to be fully complete.")
    parser.add_argument("--skip-coverage", action="store_true", help="Skip plan-to-issue requirement coverage validation.")
    parser.add_argument("--audit-local", action="store_true", help="Audit local plan/issues state for stale or orphaned workflow files.")
    parser.add_argument("--skip-skill", action="store_true", help="Skip skill quick validation.")
    parser.add_argument("--skip-english", action="store_true", help="Skip workflow English scan.")
    args = parser.parse_args()

    checks: list[tuple[str, int]] = []
    python = sys.executable

    if args.plan:
        checks.append(
            run(
                [python, str(SKILL_DIR / "scripts" / "validate_plan.py"), args.plan],
                label="plan validation",
            )
        )
        checks.append(
            run(
                [python, str(SKILL_DIR / "scripts" / "plan_quality_lint.py"), args.plan],
                label="plan quality lint",
            )
        )
    if args.issues:
        checks.append(
            run(
                [python, str(SKILL_DIR / "scripts" / "validate_issues_csv.py"), args.issues],
                label="issue CSV validation",
            )
        )
        checks.append(
            run(
                [python, str(SKILL_DIR / "scripts" / "validate_issue_readiness.py"), args.issues],
                label="issue readiness lint",
            )
        )
        checks.append(
            run(
                [python, str(SKILL_DIR / "scripts" / "validate_worker_evidence.py"), args.issues],
                label="worker evidence validation",
            )
        )
    if args.plan and args.issues and not args.skip_coverage:
        checks.append(
            run(
                [
                    python,
                    str(SKILL_DIR / "scripts" / "validate_requirement_coverage.py"),
                    "--plan",
                    args.plan,
                    "--issues",
                    args.issues,
                ],
                label="requirement coverage validation",
            )
        )
        status_command = [
            python,
            str(SKILL_DIR / "scripts" / "workflow_status.py"),
            "--plan",
            args.plan,
            "--issues",
            args.issues,
        ]
        if args.require_complete:
            status_command.append("--require-complete")
        checks.append(run(status_command, label="workflow status"))
        report_command = [
            python,
            str(SKILL_DIR / "scripts" / "workflow_report.py"),
            "--plan",
            args.plan,
            "--issues",
            args.issues,
        ]
        if args.evidence:
            report_command.extend(["--evidence", args.evidence])
        if args.require_complete:
            report_command.append("--require-complete")
        checks.append(run(report_command, label="workflow report"))
        checks.append(
            run(
                [
                    python,
                    str(SKILL_DIR / "scripts" / "workflow_doctor.py"),
                    "--plan",
                    args.plan,
                    "--issues",
                    args.issues,
                ],
                label="workflow doctor",
            )
        )

    if args.preflight:
        if not (args.plan and args.issues):
            print("==> workflow preflight")
            print("error: --preflight requires --plan and --issues\n")
            checks.append(("workflow preflight", 1))
        else:
            preflight_command = [
                python,
                str(SKILL_DIR / "scripts" / "workflow_preflight.py"),
                "--plan",
                args.plan,
                "--issues",
                args.issues,
            ]
            if args.batch:
                preflight_command.extend(["--batch", args.batch])
            if args.allow_dirty:
                preflight_command.append("--allow-dirty")
            checks.append(run(preflight_command, label="workflow preflight"))

    if args.all_csv_templates:
        for template in sorted((SKILL_DIR / "assets").glob("*.csv")):
            if "{{" in template.read_text(encoding="utf-8"):
                continue
            checks.append(
                run(
                    [python, str(SKILL_DIR / "scripts" / "validate_issues_csv.py"), str(template)],
                    label=f"CSV template validation: {template.name}",
                )
            )
            checks.append(
                run(
                    [python, str(SKILL_DIR / "scripts" / "validate_issue_readiness.py"), str(template)],
                    label=f"CSV template readiness: {template.name}",
                )
            )
            checks.append(
                run(
                    [python, str(SKILL_DIR / "scripts" / "validate_worker_evidence.py"), str(template)],
                    label=f"CSV template worker evidence: {template.name}",
                )
            )

    if not args.fast:
        checks.append(run([python, str(SKILL_DIR / "scripts" / "validate_workflow.py")], label="workflow validation"))

    if not args.skip_skill:
        quick_validate = Path.home() / ".claude" / "skills" / ".system" / "skill-creator" / "scripts" / "quick_validate.py"
        if quick_validate.exists():
            checks.append(run([python, str(quick_validate), str(SKILL_DIR)], label="skill quick validation"))
        else:
            print("==> skill quick validation")
            print(f"warning: quick_validate.py not found at {quick_validate}; check skipped\n")
    else:
        print("==> skill quick validation")
        print("skipped by --skip-skill\n")

    checks.append(check_generated_files())
    if not args.skip_english:
        checks.append(check_english())

    if args.audit_local:
        checks.append(
            run(
                [
                    python,
                    str(SKILL_DIR / "scripts" / "workflow_audit.py"),
                    "--current-only",
                    "--quiet",
                    "--ignore-stale",
                ],
                label="local workflow audit",
            )
        )

    if args.self_test:
        checks.append(run([python, str(SKILL_DIR / "scripts" / "validate_profile.py")], label="profile validation"))
        checks.append(run([python, str(SKILL_DIR / "scripts" / "detect_stack.py"), "--report-only"], label="stack detection report"))

    failed = [(label, code) for label, code in checks if code != 0]
    if failed:
        print("Failed checks:")
        for label, code in failed:
            print(f"- {label}: exit {code}")
        return 1

    print("All requested workflow checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
