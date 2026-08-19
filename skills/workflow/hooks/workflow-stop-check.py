#!/usr/bin/env python3
"""Stop hook for vibestack-workflow guardrails.

Optional. Installed with `install.sh --with-hooks` and wired into the host
agent's Stop hook by the adopting repository.
"""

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
        if (candidate / ".vibestack").exists() or (candidate / ".git").exists():
            return candidate
    return Path.cwd()


REPO_ROOT = find_repo_root()


def find_skill_scripts() -> Path:
    """Locate the installed skill under any supported agent layout."""
    sibling = Path(__file__).resolve().parents[1] / "scripts"
    if sibling.exists():
        return sibling
    for base in (".claude", ".codex", ".agents"):
        candidate = REPO_ROOT / base / "skills" / "vibestack-workflow" / "scripts"
        if candidate.exists():
            return candidate
    return sibling


SKILL_SCRIPTS = find_skill_scripts()
RELEVANT_PREFIXES = (
    ".claude/skills/vibestack-workflow",
    ".codex/skills/vibestack-workflow",
    ".agents/skills/vibestack-workflow",
    ".vibestack",
)


def load_hook_input() -> dict:
    """Read the host's JSON payload without blocking.

    A non-tty stdin is not proof that data is coming: an open pipe with no
    writer would make a plain json.load hang forever and stall the host agent.
    Wait briefly for readable data, then give up.
    """
    if sys.stdin.isatty():
        return {}
    try:
        import select

        readable, _, _ = select.select([sys.stdin], [], [], 1.0)
        if not readable:
            return {}
        payload = sys.stdin.read()
    except Exception:
        return {}
    try:
        return json.loads(payload) if payload.strip() else {}
    except json.JSONDecodeError:
        return {}


def python_bin() -> str:
    local_python = REPO_ROOT / ".venv" / "bin" / "python"
    if local_python.exists():
        return str(local_python)
    return sys.executable


def run(command: list[str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    """Run a check. A hook must never crash the host agent, so a timeout or a
    missing interpreter degrades to a warning rather than a traceback."""
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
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
    except subprocess.TimeoutExpired:
        warn(f"check timed out after {timeout}s: {' '.join(command[:2])}")
    except OSError as exc:
        warn(f"check could not run: {exc}")
    return subprocess.CompletedProcess(command, 0, "", "")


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
        print("workflow hook: latest workflow is not complete.")
        print(f"- active rows: {', '.join(active_rows) or 'none'}")
        print(f"- incomplete rows: {', '.join(incomplete_rows) or 'none'}")
    elif active_rows:
        print("workflow hook advisory: latest workflow still has active rows.")
        print(f"- active rows: {', '.join(active_rows)}")
    elif incomplete_rows:
        print("workflow hook advisory: latest workflow has incomplete rows.")
        print(f"- incomplete rows: {', '.join(incomplete_rows)}")


def warn(message: str) -> None:
    print(f"workflow hook warning: {message}", file=sys.stderr)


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
    require_complete = os.environ.get("VIBESTACK_WORKFLOW_HOOK_REQUIRE_COMPLETE") == "1"
    print_workflow_status_advisory(active_rows, incomplete_rows, require_complete=require_complete)
    return workflow_completion_code(active_rows, incomplete_rows, require_complete=require_complete)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run vibestack-workflow Stop-hook guardrails.")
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
                "--fast",
            ],
            timeout=90,
        )
        if result.returncode != 0:
            print("workflow hook failed.")
            print_result(result)
            return result.returncode
        print("workflow hook: workflow checks passed.")

    if not args.skip_status:
        return active_workflow_warning()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
