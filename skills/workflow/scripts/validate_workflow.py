#!/usr/bin/env python3
"""Validate the workflow skill and local agent rules."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

from plan_utils import atomic_write_text
from validate_plan import (
    COMMON_REQUIRED_HEADINGS,
    COMMON_REQUIRED_LABELS,
    FIGMA_CONDITIONAL_LABELS,
    RUBRIC_DIMENSIONS,
    STANDARD_REQUIRED_HEADINGS,
    STANDARD_REQUIRED_LABELS,
)

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_DIR / "scripts"
PACKAGE_ROOT = SKILL_DIR.parents[1]
REPO_ROOT = PACKAGE_ROOT
TEST_MAP_PATH_RE = re.compile(r"`([A-Za-z0-9_./-]+/[^`]+)`")
SCRIPT_NAME_RE = re.compile(r"\b([a-z0-9_]+\.py)\b")
GUIDE_SCRIPT_PATH_RE = re.compile(r"scripts/([a-z0-9_]+\.py)")
GUIDE_BARE_SCRIPT_RE = re.compile(r"`([a-z0-9_]+\.py)`")
NUMBERED_STEP_RE = re.compile(r"^\d+\.\s+(?P<text>.+)$", re.MULTILINE)
PLAN_TEMPLATE_EXTRA_ANCHORS = [
    "Requirement completeness score",
    "Template tier",
    "Final persona scores",
    "blocking gaps",
    "## Persona Pack Strategy",
    "## Subagent Delegation Strategy",
]
FAST_TEMPLATE_ANCHORS = [
    *COMMON_REQUIRED_HEADINGS,
    *COMMON_REQUIRED_LABELS,
    "Requirement completeness score",
]
# Library modules without a CLI entrypoint; excluded from the --help sweep.
NON_CLI_SCRIPTS = {"plan_utils.py", "profile.py"}

HELP_RUNNER_CODE = """
import contextlib, io, json, runpy, sys
payload = json.loads(sys.argv[1])
sys.path.insert(0, payload["scripts_dir"])
failures = []
for path in payload["paths"]:
    name = path.rsplit("/", 1)[-1]
    sys.argv = [name, "--help"]
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            runpy.run_path(path, run_name="__main__")
        failures.append(name + ": --help did not exit")
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 0
        if code not in (0, None):
            failures.append(name + f": --help exit {code}")
    except BaseException as exc:
        failures.append(name + f": {type(exc).__name__}: {exc}")
if failures:
    print("\\n".join(failures))
    sys.exit(1)
"""


def requires_english_artifacts() -> bool:
    """Shipped package content is English; adopting repos may differ."""
    try:
        from profile import load_profile

        return load_profile().requires_english_artifacts()
    except Exception:
        return True


def run(
    command: list[str],
    *,
    cwd: Path = REPO_ROOT,
    check_output: bool = False,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        command,
        cwd=cwd,
        env=env,
        text=True,
        stdout=subprocess.PIPE if check_output else subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        check=False,
    )


def add_error(errors: list[str], message: str, result: subprocess.CompletedProcess | None = None) -> None:
    if result and result.stderr:
        errors.append(f"{message}: {result.stderr.strip()}")
    else:
        errors.append(message)


def assert_no_matches(errors: list[str], command: list[str], message: str) -> None:
    result = run(command, check_output=True)
    if result.returncode == 0:
        output = (result.stdout or "").strip()
        errors.append(f"{message}: {output}")
    elif result.returncode != 1:
        add_error(errors, message, result)


def workflow_scripts() -> list[Path]:
    return sorted(path for path in SCRIPTS_DIR.glob("*.py"))


def validate_gitignore(errors: list[str]) -> None:
    gitignore_path = PACKAGE_ROOT / ".gitignore"
    if not gitignore_path.exists():
        return
    gitignore = gitignore_path.read_text(encoding="utf-8")
    for required in ("plan/", "issues/"):
        if required not in gitignore.splitlines():
            errors.append(f".gitignore is missing {required}")


def validate_skill_files(errors: list[str]) -> None:
    required_files = [
        SKILL_DIR / "SKILL.md",
        PACKAGE_ROOT / "CHANGELOG.md",
        PACKAGE_ROOT / "dist" / "codex" / "agents" / "openai.yaml",
        SKILL_DIR / "assets" / "_template.md",
        SKILL_DIR / "assets" / "_template-fast.md",
        SKILL_DIR / "assets" / "_template-standard.md",
        SKILL_DIR / "assets" / "_template-prd-strict.md",
        SKILL_DIR / "assets" / "_template.csv",
        SKILL_DIR / "assets" / "_scope-template.csv",
        SKILL_DIR / "references" / "project-map-template.md",
        SKILL_DIR / "references" / "testing-policy.md",
        SKILL_DIR / "references" / "test-map-template.md",
        SKILL_DIR / "references" / "contract-checklists.md",
        SKILL_DIR / "references" / "issue-csv-spec.md",
        SKILL_DIR / "references" / "workflow-command-guide.md",
        SKILL_DIR / "references" / "persona-packs.md",
        SKILL_DIR / "references" / "product-design-judgment.md",
        SKILL_DIR / "references" / "delegation-and-closure.md",
        SKILL_DIR / "references" / "visual-runtime-verification.md",
        SKILL_DIR / "references" / "plan-quality-example.md",
        SKILL_DIR / "references" / "plan-quality-example-issues.csv",
        SKILL_DIR / "references" / "model-adaptation.md",
        SKILL_DIR / "hooks" / "workflow-stop-check.py",
        SKILL_DIR / "profiles" / "generic.yml",
        PACKAGE_ROOT / "LICENSE",
        PACKAGE_ROOT / "README.md",
        PACKAGE_ROOT / ".claude-plugin" / "plugin.json",
        PACKAGE_ROOT / ".claude-plugin" / "marketplace.json",
    ]

    for path in required_files:
        if not path.exists():
            errors.append(f"required workflow file is missing: {path}")

    skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    if "name: vibestack-workflow" not in skill_text:
        errors.append("SKILL.md frontmatter must name vibestack-workflow")
    if "disable-model-invocation: true" not in skill_text:
        errors.append("SKILL.md must set disable-model-invocation: true (explicit invocation only)")
    if "persona-packs.md" not in skill_text:
        errors.append("SKILL.md must reference persona-packs.md")
    if "version:" not in skill_text.split("---", 2)[1]:
        errors.append("SKILL.md frontmatter metadata must declare a version")
    changelog_path = PACKAGE_ROOT / "CHANGELOG.md"
    if changelog_path.exists():
        changelog = changelog_path.read_text(encoding="utf-8")
        if not re.search(r"^## \d+\.\d+\.\d+", changelog, re.MULTILINE):
            errors.append("CHANGELOG.md must contain at least one '## <semver>' release heading")
    openai_yaml = (PACKAGE_ROOT / "dist" / "codex" / "agents" / "openai.yaml").read_text(encoding="utf-8")
    if "$vibestack-workflow" not in openai_yaml:
        errors.append("agents/openai.yaml default_prompt must mention $vibestack-workflow")
    if "allow_implicit_invocation: false" not in openai_yaml:
        errors.append("agents/openai.yaml must keep implicit invocation disabled to match the invocation policy")

    adopt_skill = PACKAGE_ROOT / "skills" / "adopt" / "SKILL.md"
    if adopt_skill.exists():
        adopt_text = adopt_skill.read_text(encoding="utf-8")
        if "disable-model-invocation: true" not in adopt_text:
            errors.append("adopt SKILL.md must set disable-model-invocation: true")


def validate_script_inventory(errors: list[str]) -> None:
    """Every script must be documented; every documented script must exist."""
    skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    command_guide = (SKILL_DIR / "references" / "workflow-command-guide.md").read_text(encoding="utf-8")
    script_names = {path.name for path in workflow_scripts()}

    for name in sorted(script_names):
        if name in NON_CLI_SCRIPTS:
            continue
        if name not in command_guide:
            errors.append(f"workflow-command-guide.md is missing script: {name}")

    documented_scripts = set(GUIDE_SCRIPT_PATH_RE.findall(command_guide))
    documented_scripts.update(GUIDE_BARE_SCRIPT_RE.findall(command_guide))
    for documented in sorted(documented_scripts):
        if documented.endswith(".py") and documented not in script_names and documented != "workflow-stop-check.py":
            errors.append(f"workflow-command-guide.md references a missing script: {documented}")


def extract_numbered_steps(text: str, heading: str) -> list[str]:
    pattern = re.compile(rf"^## {re.escape(heading)}\s*$(?P<body>.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
    match = pattern.search(text)
    if not match:
        return []
    return [step.group("text").strip() for step in NUMBERED_STEP_RE.finditer(match.group("body"))]


def validate_plan_template_quality_gates(errors: list[str]) -> None:
    standard_template = (SKILL_DIR / "assets" / "_template-standard.md").read_text(encoding="utf-8")
    compat_template = (SKILL_DIR / "assets" / "_template.md").read_text(encoding="utf-8")
    prd_strict_template = (SKILL_DIR / "assets" / "_template-prd-strict.md").read_text(encoding="utf-8")
    full_anchors = [
        *COMMON_REQUIRED_HEADINGS,
        *STANDARD_REQUIRED_HEADINGS,
        *COMMON_REQUIRED_LABELS,
        *STANDARD_REQUIRED_LABELS,
        *FIGMA_CONDITIONAL_LABELS,
        *RUBRIC_DIMENSIONS,
        *PLAN_TEMPLATE_EXTRA_ANCHORS,
    ]
    for template_name, template_text in (
        ("_template-standard.md", standard_template),
        ("_template.md", compat_template),
        ("_template-prd-strict.md", prd_strict_template),
    ):
        for anchor in dict.fromkeys(full_anchors):
            if anchor not in template_text:
                errors.append(f"{template_name} is missing quality-gate anchor: {anchor}")
    if "- Template tier: `standard`" not in standard_template:
        errors.append("_template-standard.md must declare the standard template tier")
    if "- Template tier: `standard`" not in compat_template:
        errors.append("_template.md must remain the standard compatibility template")
    if "- Template tier: `prd-strict`" not in prd_strict_template:
        errors.append("_template-prd-strict.md must declare the prd-strict template tier")

    fast_template = (SKILL_DIR / "assets" / "_template-fast.md").read_text(encoding="utf-8")
    for anchor in dict.fromkeys(FAST_TEMPLATE_ANCHORS):
        if anchor not in fast_template:
            errors.append(f"fast plan template is missing quality-gate anchor: {anchor}")
    if "- Template tier: `fast`" not in fast_template:
        errors.append("_template-fast.md must declare the fast template tier")
    for forbidden in ("## Persona Plan Review", "## Figma Design Contract"):
        if forbidden in fast_template:
            errors.append(f"fast plan template must stay lightweight; remove section: {forbidden}")




def validate_csv_traceability_templates(errors: list[str]) -> None:
    for path in sorted((SKILL_DIR / "assets").glob("*.csv")):
        content = path.read_text(encoding="utf-8")
        rows = csv.DictReader(StringIO(content))
        for row_number, row in enumerate(rows, start=2):
            notes = (row.get("Notes") or "").strip()
            if "Requirements: R" not in notes:
                errors.append(f"{path.name} row {row_number}: Notes must include Requirements traceability")
            if "Figma:" not in notes:
                errors.append(f"{path.name} row {row_number}: Notes must include Figma traceability")
            for required in (
                "Role owner:",
                "Review personas:",
                "Persona packs:",
                "Contract domains:",
                "Delegation:",
                "Acceptance evidence:",
                "Worker evidence:",
                "Score source:",
            ):
                if required not in notes:
                    errors.append(f"{path.name} row {row_number}: Notes must include {required}")


def validate_figma_mcp_rule(errors: list[str]) -> None:
    required_paths = [
        SKILL_DIR / "references" / "visual-runtime-verification.md",
    ]
    for path in required_paths:
        text = path.read_text(encoding="utf-8")
        if "Figma MCP" not in text:
            errors.append(f"{path} must document a Figma MCP tool for Figma work")


def validate_workflow_prompts(errors: list[str]) -> None:
    prompt_paths = [
        PACKAGE_ROOT / "dist" / "codex" / "agents" / "openai.yaml",
    ]
    for path in prompt_paths:
        text = path.read_text(encoding="utf-8")
        if "strongly verify" in text:
            errors.append(f"{path} must avoid strongly verify prompt bias")


def validate_hook_command(errors: list[str]) -> None:
    hook = SKILL_DIR / "hooks" / "workflow-stop-check.py"
    text = hook.read_text(encoding="utf-8")
    if "/Users/" in text or "/home/" in text:
        errors.append("hooks/workflow-stop-check.py must not hard-code an absolute local path")


def validate_script_help(errors: list[str]) -> None:
    """Batch every script's --help through one child process."""
    paths = [str(path) for path in workflow_scripts() if path.name not in NON_CLI_SCRIPTS]
    paths.append(str(SKILL_DIR / "hooks" / "workflow-stop-check.py"))
    payload = json.dumps({"scripts_dir": str(SCRIPTS_DIR), "paths": paths})
    result = run([sys.executable, "-c", HELP_RUNNER_CODE, payload], check_output=True)
    if result.returncode != 0:
        output = (result.stdout or "").strip() or (result.stderr or "").strip()
        errors.append(f"script --help checks failed: {output}")


def validate_commands(errors: list[str]) -> None:
    commands = [
        [
            sys.executable,
            str(SCRIPTS_DIR / "validate_plan.py"),
            str(SKILL_DIR / "references" / "plan-quality-example.md"),
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "plan_quality_lint.py"),
            str(SKILL_DIR / "references" / "plan-quality-example.md"),
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "validate_issues_csv.py"),
            str(SKILL_DIR / "references" / "plan-quality-example-issues.csv"),
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "validate_issue_readiness.py"),
            str(SKILL_DIR / "references" / "plan-quality-example-issues.csv"),
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "validate_worker_evidence.py"),
            str(SKILL_DIR / "references" / "plan-quality-example-issues.csv"),
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "validate_requirement_coverage.py"),
            "--plan",
            str(SKILL_DIR / "references" / "plan-quality-example.md"),
            "--issues",
            str(SKILL_DIR / "references" / "plan-quality-example-issues.csv"),
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "workflow_status.py"),
            "--plan",
            str(SKILL_DIR / "references" / "plan-quality-example.md"),
            "--issues",
            str(SKILL_DIR / "references" / "plan-quality-example-issues.csv"),
            "--require-complete",
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "workflow_report.py"),
            "--plan",
            str(SKILL_DIR / "references" / "plan-quality-example.md"),
            "--issues",
            str(SKILL_DIR / "references" / "plan-quality-example-issues.csv"),
            "--require-complete",
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "workflow_doctor.py"),
            "--plan",
            str(SKILL_DIR / "references" / "plan-quality-example.md"),
            "--issues",
            str(SKILL_DIR / "references" / "plan-quality-example-issues.csv"),
            "--json",
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "migrate_workflow_files.py"),
            "--plan",
            str(SKILL_DIR / "references" / "plan-quality-example.md"),
            "--issues",
            str(SKILL_DIR / "references" / "plan-quality-example-issues.csv"),
        ],
        [sys.executable, "-m", "pytest", str(PACKAGE_ROOT / "tests"), "-q"],
        [sys.executable, str(SCRIPTS_DIR / "validate_profile.py")],
    ]
    for csv_template in sorted((SKILL_DIR / "assets").glob("*.csv")):
        if "{{" in csv_template.read_text(encoding="utf-8"):
            continue
        commands.append([sys.executable, str(SCRIPTS_DIR / "validate_issues_csv.py"), str(csv_template)])
        commands.append([sys.executable, str(SCRIPTS_DIR / "validate_issue_readiness.py"), str(csv_template)])
        commands.append([sys.executable, str(SCRIPTS_DIR / "validate_worker_evidence.py"), str(csv_template)])
    for command in commands:
        result = run(command)
        if result.returncode != 0:
            add_error(errors, f"command failed: {' '.join(command)}", result)


def smoke_scope() -> str:
    from profile import load_profile

    ids = load_profile().scope_ids()
    return ids[0] if ids else "code"


def smoke_identity() -> tuple[str, str]:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S")
    return timestamp, f"workflow-smoke-test-{os.getpid()}"


def smoke_env(state_dir: Path) -> dict[str, str]:
    plan_dir = state_dir / "plan"
    issues_dir = state_dir / "issues"
    plan_dir.mkdir(parents=True, exist_ok=True)
    issues_dir.mkdir(parents=True, exist_ok=True)
    return {
        "VIBESTACK_WORKFLOW_PLAN_DIR": str(plan_dir),
        "VIBESTACK_WORKFLOW_ISSUES_DIR": str(issues_dir),
    }


def smoke_plan_and_csv(errors: list[str], state_dir: Path) -> None:
    timestamp, slug = smoke_identity()
    env = smoke_env(state_dir)
    plan_path = Path(env["VIBESTACK_WORKFLOW_PLAN_DIR"]) / f"{timestamp}-{slug}.md"

    plan_result = run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "create_plan.py"),
            "--task",
            "workflow smoke test",
            "--complexity",
            "simple",
            "--slug",
            slug,
            "--timestamp",
            timestamp,
            "--created-at",
            "2000-01-01T00:00:00+00:00",
            "--template",
        ],
        extra_env=env,
    )
    if plan_result.returncode != 0:
        add_error(errors, "plan smoke failed", plan_result)
        return

    csv_result = run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "create_issues_csv.py"),
            "--plan",
            str(plan_path),
            "--scope",
            smoke_scope(),
        ],
        extra_env=env,
    )
    if csv_result.returncode != 0:
        add_error(errors, "issue CSV smoke failed", csv_result)


def smoke_bootstrap(errors: list[str], state_dir: Path) -> None:
    timestamp, base_slug = smoke_identity()
    modes = [
        ("fast", ["--complexity", "simple"], False),
        ("standard", ["--complexity", "medium"], True),
        ("prd-strict", ["--workflow-mode", "prd-strict"], True),
    ]
    for mode, mode_args, expects_persona in modes:
        slug = f"{base_slug}-{mode}"
        env = smoke_env(state_dir / f"bootstrap-{mode}")
        plan_path = Path(env["VIBESTACK_WORKFLOW_PLAN_DIR"]) / f"{timestamp}-{slug}.md"
        issue_path = Path(env["VIBESTACK_WORKFLOW_ISSUES_DIR"]) / f"{timestamp}-{slug}.csv"

        result = run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "bootstrap_workflow.py"),
                "--task",
                f"workflow {mode} smoke test",
                "--scope",
                smoke_scope(),
                "--slug",
                slug,
                "--timestamp",
                timestamp,
                "--created-at",
                "2000-01-01T00:00:00+00:00",
                *mode_args,
            ],
            extra_env=env,
        )
        if result.returncode != 0:
            add_error(errors, f"{mode} bootstrap smoke failed", result)
            continue
        for path in (plan_path, issue_path):
            if not path.exists():
                errors.append(f"{mode} bootstrap smoke did not create: {path}")
        if not plan_path.exists():
            continue

        plan_text = plan_path.read_text(encoding="utf-8")
        expected_snippets = [
            f"# Plan: workflow {mode} smoke test",
            f"- Type: `{smoke_scope()}`",
            f"- Mode: `{mode}`",
            f"- Template tier: `{mode}`",
            'workflow_schema: "2"',
            f"- Plan path: `{plan_path}`",
            f"- Issue CSV path: `{issue_path}`",
        ]
        for snippet in expected_snippets:
            if snippet not in plan_text:
                errors.append(f"{mode} bootstrap smoke plan is missing prefilled snippet: {snippet}")

        has_persona_section = "## Persona Plan Review" in plan_text
        if expects_persona and not has_persona_section:
            errors.append(f"{mode} bootstrap smoke plan is missing persona review sections")
        if not expects_persona and has_persona_section:
            errors.append(f"{mode} bootstrap smoke plan should not include persona review sections")


def smoke_closure_scripts(errors: list[str], state_dir: Path) -> None:
    timestamp, slug = smoke_identity()
    closure_dir = state_dir / "closure"
    closure_dir.mkdir(parents=True, exist_ok=True)
    plan_path = closure_dir / f"{timestamp}-{slug}-closure.md"
    issue_path = closure_dir / f"{timestamp}-{slug}-closure.csv"
    evidence_path = closure_dir / f"{timestamp}-{slug}-evidence.jsonl"
    issue_csv = """ID,Title,Description,Acceptance,Test_Method,Tools,Dev_Status,Review1_Status,Regression_Status,Files,Dependencies,Notes
WF1,Closure smoke row,Validate workflow closure helper scripts,Closure helper scripts can read requirement coverage and completed status,manual: smoke,none,DONE,DONE,DONE,README.md,none,Requirements: R1|R2; Figma: none; Role owner: workflow-maintainer; Review personas: validation-reviewer; Persona packs: workflow-maintainer|validation-reviewer; Contract domains: none; Delegation: optional bounded worker only; Acceptance evidence: row Test_Method and row Acceptance; Worker evidence: required when delegated otherwise none; Score source: plan Persona Plan Review iteration 1
"""
    plan_text = """---
mode: plan
task: workflow closure smoke
created_at: "2000-01-01T00:00:00+00:00"
complexity: simple
workflow_schema: "2"
---

# Workflow Closure Smoke

## Source Requirement Traceability

- Source inventory needed: yes.
- `R1`: Validate requirement coverage.
- `R2`: Validate workflow completion status.
- Requirement coverage: `R1` and `R2` are covered by `WF1`.
- Dropped or merged source details: None.

## Figma Design Contract

- Figma inventory needed: no.
- `F1` source node: N/A.
"""
    atomic_write_text(plan_path, plan_text)
    atomic_write_text(issue_path, issue_csv)

    commands = [
        [
            sys.executable,
            str(SCRIPTS_DIR / "validate_requirement_coverage.py"),
            "--plan",
            str(plan_path),
            "--issues",
            str(issue_path),
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "workflow_status.py"),
            "--plan",
            str(plan_path),
            "--issues",
            str(issue_path),
            "--require-complete",
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "workflow_report.py"),
            "--plan",
            str(plan_path),
            "--issues",
            str(issue_path),
            "--require-complete",
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "validate_worker_scope.py"),
            str(issue_path),
            "--id",
            "WF1",
            "--changed-file",
            "README.md",
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "build_worker_prompt.py"),
            str(issue_path),
            "--id",
            "WF1",
            "--summary",
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "build_worker_prompt.py"),
            str(issue_path),
            "--id",
            "WF1",
        ],
        [
            sys.executable,
            str(SCRIPTS_DIR / "build_worker_prompt.py"),
            str(issue_path),
            "--id",
            "WF1",
            "--full-persona",
        ],
        [sys.executable, str(SCRIPTS_DIR / "workflow_audit.py"), "--json"],
        [sys.executable, str(SCRIPTS_DIR / "workflow_doctor.py"), "--heal", "--json"],
    ]
    env = smoke_env(state_dir / "closure-state")
    for command in commands:
        result = run(command, extra_env=env)
        if result.returncode != 0:
            add_error(errors, f"closure smoke failed: {' '.join(command)}", result)
    evidence_command = [
        sys.executable,
        str(SCRIPTS_DIR / "record_test_evidence.py"),
        "--issues",
        str(issue_path),
        "--row",
        "WF1",
        "--label",
        "closure-smoke",
        "--output",
        str(evidence_path),
        "--",
        sys.executable,
        "-c",
        "print('ok')",
    ]
    evidence_result = run(evidence_command, extra_env=env)
    if evidence_result.returncode != 0:
        add_error(errors, f"closure evidence smoke failed: {' '.join(evidence_command)}", evidence_result)
    report_with_evidence = [
        sys.executable,
        str(SCRIPTS_DIR / "workflow_report.py"),
        "--plan",
        str(plan_path),
        "--issues",
        str(issue_path),
        "--evidence",
        str(evidence_path),
        "--require-complete",
        "--require-evidence",
    ]
    evidence_report_result = run(report_with_evidence, extra_env=env)
    if evidence_report_result.returncode != 0:
        add_error(errors, f"closure evidence report failed: {' '.join(report_with_evidence)}", evidence_report_result)


def validate_test_map_paths(errors: list[str]) -> None:
    test_map = REPO_ROOT / ".vibestack" / "test-map.md"
    if not test_map.exists():
        return
    text = test_map.read_text(encoding="utf-8")
    for match in TEST_MAP_PATH_RE.finditer(text):
        relative_path = match.group(1)
        if not (REPO_ROOT / relative_path).exists():
            errors.append(f"test-map path does not exist: {relative_path}")


def validate_no_generated_files(errors: list[str]) -> None:
    generated = sorted({
        path
        for root in (PACKAGE_ROOT / "skills",)
        for pattern in ("__pycache__", "*.pyc")
        for path in root.rglob(pattern)
    })
    if generated:
        shown = ", ".join(str(path.relative_to(PACKAGE_ROOT)) for path in generated[:5])
        suffix = f" (+{len(generated) - 5} more)" if len(generated) > 5 else ""
        errors.append(f"generated Python cache files found: {shown}{suffix}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the workflow skill and local agent rules.")
    parser.parse_args()

    errors: list[str] = []
    if shutil.which("rg") is None:
        print("warning: rg not found; skipping the artifact language scan")
    elif requires_english_artifacts():
        assert_no_matches(
            errors,
            ["rg", "-n", "[\\p{Han}]", str(SKILL_DIR), str(SKILL_DIR / "profiles")],
            "non-English text found in shipped workflow files",
        )

    validate_gitignore(errors)
    validate_skill_files(errors)
    validate_script_inventory(errors)
    validate_plan_template_quality_gates(errors)
    validate_csv_traceability_templates(errors)
    validate_figma_mcp_rule(errors)
    validate_workflow_prompts(errors)
    validate_hook_command(errors)
    validate_script_help(errors)
    validate_commands(errors)
    validate_test_map_paths(errors)
    with tempfile.TemporaryDirectory(prefix="vibestack-workflow-smoke-") as smoke_root:
        state_dir = Path(smoke_root)
        smoke_plan_and_csv(errors, state_dir)
        smoke_bootstrap(errors, state_dir)
        smoke_closure_scripts(errors, state_dir)
    validate_no_generated_files(errors)

    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1

    print("vibestack-workflow validation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
