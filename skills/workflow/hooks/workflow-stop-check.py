#!/usr/bin/env python3
"""Codex Stop hook for PromptRanks workflow guardrails."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

def find_repo_root(start: Path | None = None) -> Path:
    path = (start or Path(__file__)).resolve()
    for candidate in [path, *path.parents]:
        if (candidate / ".git").exists() or (candidate / "AGENTS.md").exists():
            return candidate
    return Path.cwd()


REPO_ROOT = find_repo_root()
SKILL_SCRIPTS = REPO_ROOT / ".codex" / "skills" / "promptranks-workflow" / "scripts"
RELEVANT_PREFIXES = (
    ".codex/skills/promptranks-workflow",
    ".codex/hooks",
    ".codex/hooks.json",
    ".agents/skills/promptranks-workflow",
    ".agents/skills/promptranks-validation",
    "AGENTS.md",
)


def load_hook_input() -> dict:
    try:
        if not sys.stdin.isatty():
            return json.load(sys.stdin)
    except Exception:
        return {}
    return {}


def python_bin() -> str:
    local_python = REPO_ROOT / ".venv" / "bin" / "python"
    if local_python.exists():
        return str(local_python)
    return sys.executable


def run(command: list[str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )


def changed_paths() -> list[str]:
    result = run(["git", "status", "--short", "--untracked-files=all"], timeout=10)
    if result.returncode != 0:
        warn("git status failed; treating worktree as unchanged for hook checks")
        return []
    paths: list[str] = []
    for line in result.stdout.splitlines():
        value = line[3:].strip()
        if " -> " in value:
            value = value.split(" -> ", 1)[1].strip()
        if value:
            paths.append(value)
    return paths


def has_relevant_changes(paths: list[str]) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for path in paths for prefix in RELEVANT_PREFIXES)


def print_result(result: subprocess.CompletedProcess[str]) -> None:
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)


def workflow_completion_code(active_rows: list[str], incomplete_rows: list[str], *, require_complete: bool) -> int:
    if require_complete and incomplete_rows:
        return 1
    return 0


def print_workflow_status_advisory(active_rows: list[str], incomplete_rows: list[str], *, require_complete: bool) -> None:
    if require_complete and incomplete_rows:
        print("PromptRanks workflow hook: latest workflow is not complete.")
        print(f"- active rows: {', '.join(active_rows) or 'none'}")
        print(f"- incomplete rows: {', '.join(incomplete_rows) or 'none'}")
    elif active_rows:
        print("PromptRanks workflow hook advisory: latest workflow still has active rows.")
        print(f"- active rows: {', '.join(active_rows)}")
    elif incomplete_rows:
        print("PromptRanks workflow hook advisory: latest workflow has incomplete rows.")
        print(f"- incomplete rows: {', '.join(incomplete_rows)}")


def warn(message: str) -> None:
    print(f"PromptRanks workflow hook warning: {message}", file=sys.stderr)


def active_workflow_warning() -> int:
    status_script = SKILL_SCRIPTS / "workflow_status.py"
    if not status_script.exists():
        warn(f"workflow_status.py not found at {status_script}; skipping status advisory")
        return 0
    result = run([python_bin(), str(status_script), "--latest", "--json"], timeout=30)
    if result.returncode != 0:
        stderr_tail = (result.stderr or "").strip().splitlines()
        detail = stderr_tail[-1] if stderr_tail else f"exit {result.returncode}"
        if "no issue CSV files found" not in detail:
            warn(f"workflow status advisory failed and was skipped: {detail}")
        return 0
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        warn("workflow status advisory returned invalid JSON and was skipped")
        return 0
    active_rows = payload.get("active_rows") or []
    incomplete_rows = payload.get("incomplete_rows") or []
    require_complete = os.environ.get("PROMPTRANKS_WORKFLOW_HOOK_REQUIRE_COMPLETE") == "1"
    print_workflow_status_advisory(active_rows, incomplete_rows, require_complete=require_complete)
    return workflow_completion_code(active_rows, incomplete_rows, require_complete=require_complete)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run PromptRanks workflow Stop-hook guardrails.")
    parser.add_argument("--force", action="store_true", help="Run checks even when no relevant files changed.")
    parser.add_argument("--skip-status", action="store_true", help="Skip latest workflow status advisory.")
    args = parser.parse_args()

    load_hook_input()
    paths = changed_paths()
    if args.force or has_relevant_changes(paths):
        check_script = SKILL_SCRIPTS / "workflow_check.py"
        result = run(
            [
                python_bin(),
                str(check_script),
                "--all-csv-templates",
                "--skip-skill",
            ],
            timeout=120,
        )
        if result.returncode != 0:
            print("PromptRanks workflow hook failed.")
            print_result(result)
            return result.returncode
        print("PromptRanks workflow hook: workflow checks passed.")

    if not args.skip_status:
        return active_workflow_warning()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
