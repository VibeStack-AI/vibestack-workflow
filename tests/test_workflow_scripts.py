#!/usr/bin/env python3
"""Tests for the vibestack-workflow scripts, profile system, and detection."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = PACKAGE_ROOT / "skills" / "workflow"
SCRIPTS_DIR = SKILL_DIR / "scripts"
ASSETS_DIR = SKILL_DIR / "assets"
REFERENCES_DIR = SKILL_DIR / "references"

sys.path.insert(0, str(SCRIPTS_DIR))

import plan_utils  # noqa: E402
import profile as profile_module  # noqa: E402
import validate_profile  # noqa: E402
from validate_issues_csv import validate_issues_csv_content  # noqa: E402
from validate_plan import validate_plan_content  # noqa: E402

NON_CLI_SCRIPTS = {"plan_utils.py", "profile.py"}


def run_script(name: str, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / name), *args],
        cwd=cwd or PACKAGE_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


# --------------------------------------------------------------------------
# YAML subset parser
# --------------------------------------------------------------------------

def test_parses_nested_maps_lists_and_scalars():
    parsed = profile_module.parse_yaml_subset(
        """
schema: 1
project:
  name: demo
  enabled: true
  retries: 3
scopes:
  - id: api
    paths:
      - src
      - tests
    verify:
      focused: "pytest <target>"
  - id: web
    paths: ["web"]
"""
    )
    assert parsed["schema"] == 1
    assert parsed["project"] == {"name": "demo", "enabled": True, "retries": 3}
    assert [scope["id"] for scope in parsed["scopes"]] == ["api", "web"]
    assert parsed["scopes"][0]["paths"] == ["src", "tests"]
    assert parsed["scopes"][0]["verify"]["focused"] == "pytest <target>"
    assert parsed["scopes"][1]["paths"] == ["web"]


def test_strips_comments_outside_quotes_only():
    parsed = profile_module.parse_yaml_subset(
        'a: value # trailing\nb: "kept # inside"\n'
    )
    assert parsed["a"] == "value"
    assert parsed["b"] == "kept # inside"


def test_rejects_non_mapping_root():
    with pytest.raises(profile_module.ProfileError):
        profile_module.parse_yaml_subset("- one\n- two\n")


def test_bundled_generic_profile_parses():
    data = profile_module.load_yaml(profile_module.bundled_profiles_dir() / "generic.yml")
    assert data["schema"] == profile_module.CURRENT_PROFILE_SCHEMA
    assert {scope["id"] for scope in data["scopes"]} == {"code", "workflow-only"}


# --------------------------------------------------------------------------
# Profile merge and accessors
# --------------------------------------------------------------------------

def test_deep_merge_replaces_lists_and_merges_maps():
    merged = profile_module.deep_merge(
        {"a": {"x": 1, "y": 2}, "list": [1, 2, 3]},
        {"a": {"y": 9}, "list": [7]},
    )
    assert merged["a"] == {"x": 1, "y": 9}
    # Lists replace so a project can narrow an inherited list, not only extend it.
    assert merged["list"] == [7]


def write_profile(root: Path, body: str) -> None:
    (root / ".vibestack").mkdir(parents=True, exist_ok=True)
    (root / ".vibestack" / "profile.yml").write_text(body, encoding="utf-8")


def test_project_profile_overrides_generic(tmp_path):
    write_profile(
        tmp_path,
        """
schema: 1
scopes:
  - id: only-scope
    paths: ["."]
    verify:
      focused: "pytest -q"
sensitive_paths:
  - custom
""",
    )
    loaded = profile_module.load_profile(tmp_path, use_cache=False)
    assert loaded.scope_ids() == ["only-scope"]
    assert loaded.sensitive_paths() == {"custom"}
    assert loaded.verify_command("only-scope", "focused") == "pytest -q"
    # Untouched blocks still fall back to the bundled generic profile.
    assert "api" in loaded.contract_domains()


def test_missing_profile_uses_generic_defaults(tmp_path):
    loaded = profile_module.load_profile(tmp_path, use_cache=False)
    assert loaded.is_default is True
    assert loaded.scope_ids() == ["code", "workflow-only"]


def test_newer_schema_is_rejected(tmp_path):
    write_profile(tmp_path, "schema: 99\n")
    with pytest.raises(profile_module.ProfileError):
        profile_module.load_profile(tmp_path, use_cache=False)


def test_unknown_scope_lists_known_scopes(tmp_path):
    loaded = profile_module.load_profile(tmp_path, use_cache=False)
    with pytest.raises(profile_module.ProfileError) as excinfo:
        loaded.scope("nope")
    assert "workflow-only" in str(excinfo.value)


def test_plan_and_issue_dirs_follow_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("VIBESTACK_WORKFLOW_PLAN_DIR", str(tmp_path / "p"))
    monkeypatch.setenv("VIBESTACK_WORKFLOW_ISSUES_DIR", str(tmp_path / "i"))
    assert plan_utils.get_plans_dir() == tmp_path / "p"
    assert plan_utils.get_issues_dir() == tmp_path / "i"


# --------------------------------------------------------------------------
# Profile validation
# --------------------------------------------------------------------------

def load_and_validate(tmp_path: Path):
    loaded = profile_module.load_profile(tmp_path, use_cache=False)
    return validate_profile.validate(loaded)


def test_validation_rejects_missing_scope_path(tmp_path):
    write_profile(tmp_path, 'schema: 1\nscopes:\n  - id: api\n    paths: ["does-not-exist"]\n')
    errors, _ = load_and_validate(tmp_path)
    assert any("path does not exist" in error for error in errors)


def test_validation_rejects_optin_that_is_also_a_default(tmp_path):
    write_profile(
        tmp_path,
        """
schema: 1
scopes:
  - id: api
    paths: ["."]
    verify:
      focused: "npm run e2e"
      opt_in:
        e2e: "npm run e2e"
""",
    )
    errors, _ = load_and_validate(tmp_path)
    assert any("must not run by default" in error for error in errors)


def test_validation_rejects_destructive_verify_command(tmp_path):
    write_profile(
        tmp_path,
        'schema: 1\nscopes:\n  - id: api\n    paths: ["."]\n    verify:\n      broad: "rm -rf build"\n',
    )
    errors, _ = load_and_validate(tmp_path)
    assert any("destructive command" in error for error in errors)


def test_validation_warns_when_no_focused_check(tmp_path):
    write_profile(tmp_path, 'schema: 1\nscopes:\n  - id: api\n    paths: ["."]\n')
    _, warnings = load_and_validate(tmp_path)
    assert any("no focused check" in warning for warning in warnings)


def test_validation_rejects_duplicate_and_reserved_scope_ids(tmp_path):
    write_profile(
        tmp_path,
        'schema: 1\nscopes:\n  - id: none\n    paths: ["."]\n  - id: api\n    paths: ["."]\n  - id: api\n    paths: ["."]\n',
    )
    errors, _ = load_and_validate(tmp_path)
    assert any("reserved scope id" in error for error in errors)
    assert any("duplicate scope id" in error for error in errors)


# --------------------------------------------------------------------------
# Stack detection
# --------------------------------------------------------------------------

def test_detects_node_and_python_scopes(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "package.json").write_text(
        '{"scripts": {"test:unit": "vitest", "build": "vite build", "e2e": "playwright test"},'
        ' "dependencies": {"react": "18"}}',
        encoding="utf-8",
    )
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "pyproject.toml").write_text("[tool.poetry]\nname='x'\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()

    result = run_script("detect_stack.py", "--root", str(tmp_path), "--json")
    assert result.returncode == 0, result.stderr
    import json

    draft = json.loads(result.stdout)
    ids = {scope["id"] for scope in draft["scopes"]}
    assert {"web-web", "service-api", "workflow-only"} <= ids

    web = next(scope for scope in draft["scopes"] if scope["id"] == "web-web")
    assert web["verify"]["focused"] == "npm run test:unit"
    # Expensive checks must land under opt_in, never as a default.
    assert web["verify"]["opt_in"]["e2e"] == "npm run e2e"
    assert "client-surface" in web["personas"]


def test_ci_commands_do_not_cross_ecosystems(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "requirements.txt").write_text("fastapi\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "ci.yml").write_text(
        "jobs:\n  a:\n    steps:\n      - run: npm run lint\n      - run: npm test\n",
        encoding="utf-8",
    )
    import json

    result = run_script("detect_stack.py", "--root", str(tmp_path), "--json")
    draft = json.loads(result.stdout)
    api = next(scope for scope in draft["scopes"] if scope["id"] == "service-api")
    assert "npm" not in json.dumps(api["verify"])


def test_detection_reports_gaps_for_scope_without_focused_check(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "package.json").write_text('{"scripts": {"build": "tsc"}}', encoding="utf-8")
    result = run_script("detect_stack.py", "--root", str(tmp_path), "--report-only")
    assert "no focused check detected" in result.stdout


# --------------------------------------------------------------------------
# Shipped templates and references stay valid and project-neutral
# --------------------------------------------------------------------------

def test_bundled_csv_templates_validate():
    for path in sorted(ASSETS_DIR.glob("*.csv")):
        content = path.read_text(encoding="utf-8")
        if "{{" in content:
            continue  # rendered per scope at runtime
        assert validate_issues_csv_content(content) == [], path.name


def test_scope_template_renders_and_validates(tmp_path, monkeypatch):
    write_profile(
        tmp_path,
        """
schema: 1
scopes:
  - id: api
    paths: ["."]
    verify:
      focused: "pytest tests -q"
      broad: "pytest -q"
    personas:
      - service-layer
      - validation-reviewer
""",
    )
    monkeypatch.setenv("VIBESTACK_WORKFLOW_PROFILE", str(tmp_path / ".vibestack" / "profile.yml"))
    profile_module._CACHE.clear()
    import create_issues_csv

    rendered = create_issues_csv.render_scope_template("api")
    assert "{{" not in rendered
    assert "pytest tests -q" in rendered
    assert validate_issues_csv_content(rendered) == []


def test_plan_templates_have_no_project_specific_terms():
    banned = ("promptranks", "backoffice", "alembic", "celery", "vitest", "fastapi")
    for path in sorted(ASSETS_DIR.glob("*.md")) + sorted(REFERENCES_DIR.glob("*.md")):
        lowered = path.read_text(encoding="utf-8").lower()
        for term in banned:
            assert term not in lowered, f"{path.name} still mentions {term}"


def test_plan_quality_example_passes_validation():
    example = REFERENCES_DIR / "plan-quality-example.md"
    assert validate_plan_content(example.read_text(encoding="utf-8")) == []


def test_skill_files_disable_model_invocation():
    for path in (SKILL_DIR / "SKILL.md", PACKAGE_ROOT / "skills" / "adopt" / "SKILL.md"):
        assert "disable-model-invocation: true" in path.read_text(encoding="utf-8")


def test_codex_agent_keeps_implicit_invocation_disabled():
    text = (PACKAGE_ROOT / "dist" / "codex" / "agents" / "openai.yaml").read_text(encoding="utf-8")
    assert "allow_implicit_invocation: false" in text


def test_every_cli_script_supports_help():
    failures = []
    for path in sorted(SCRIPTS_DIR.glob("*.py")):
        if path.name in NON_CLI_SCRIPTS:
            continue
        result = subprocess.run(
            [sys.executable, str(path), "--help"], text=True, capture_output=True, check=False
        )
        if result.returncode != 0:
            failures.append(f"{path.name}: exit {result.returncode} {result.stderr.strip()[:200]}")
    assert failures == []


def test_scripts_have_no_hardcoded_absolute_paths():
    # Match a real home path, not the bare prefix used as a detection pattern.
    home_path = re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+/")
    offenders = [
        path.name
        for path in sorted(SCRIPTS_DIR.glob("*.py"))
        if home_path.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_scope_draft_is_creatable_but_not_execution_ready(tmp_path, monkeypatch):
    """A rendered scope template is a scaffold; the execution gate stays strict."""
    (tmp_path / ".git").mkdir()
    (tmp_path / "src").mkdir()
    write_profile(
        tmp_path,
        """
schema: 1
scopes:
  - id: api
    paths: ["src"]
    verify:
      focused: "pytest <target> -q"
      broad: "pytest -q"
""",
    )
    monkeypatch.setenv("VIBESTACK_WORKFLOW_PROFILE", str(tmp_path / ".vibestack" / "profile.yml"))
    monkeypatch.setenv("VIBESTACK_WORKFLOW_PLAN_DIR", str(tmp_path / "plan"))
    monkeypatch.setenv("VIBESTACK_WORKFLOW_ISSUES_DIR", str(tmp_path / "issues"))

    created = run_script(
        "bootstrap_workflow.py", "--task", "draft check", "--scope", "api", "--complexity", "simple",
        cwd=tmp_path,
    )
    assert created.returncode == 0, created.stderr
    assert "fill before execution" in created.stderr

    issue_csv = next((tmp_path / "issues").glob("*.csv"))
    gate = run_script("validate_issues_csv.py", str(issue_csv), cwd=tmp_path)
    assert gate.returncode == 1
    assert "unresolved placeholder" in gate.stderr
