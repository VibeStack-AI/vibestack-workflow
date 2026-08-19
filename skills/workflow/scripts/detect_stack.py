#!/usr/bin/env python3
"""Detect the host project's stack and emit a draft workflow profile."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from profile import find_project_root

SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
    "target", "vendor", ".next", ".nuxt", ".tox", "coverage", ".mypy_cache",
    ".pytest_cache", ".idea", ".vscode", "site-packages",
}
MAX_SCAN_DEPTH = 3

# Marker file -> (ecosystem, base scope id, primary persona pack)
MARKERS = {
    "package.json": ("node", "web", "client-surface"),
    "pyproject.toml": ("python", "service", "service-layer"),
    "requirements.txt": ("python", "service", "service-layer"),
    "setup.py": ("python", "service", "service-layer"),
    "go.mod": ("go", "service", "service-layer"),
    "Cargo.toml": ("rust", "service", "service-layer"),
    "pom.xml": ("java", "service", "service-layer"),
    "build.gradle": ("java", "service", "service-layer"),
    "build.gradle.kts": ("java", "service", "service-layer"),
    "composer.json": ("php", "service", "service-layer"),
    "Gemfile": ("ruby", "service", "service-layer"),
}
MONOREPO_MARKERS = ["pnpm-workspace.yaml", "turbo.json", "nx.json", "lerna.json", "rush.json"]

# Framework signal -> (extra persona pack, contract domains)
FRAMEWORK_SIGNALS = {
    "fastapi": ("service-layer", {"api"}),
    "django": ("service-layer", {"api", "data-model"}),
    "flask": ("service-layer", {"api"}),
    "express": ("service-layer", {"api"}),
    "nestjs": ("service-layer", {"api"}),
    "@nestjs": ("service-layer", {"api"}),
    "react": ("client-surface", set()),
    "vue": ("client-surface", set()),
    "svelte": ("client-surface", set()),
    "next": ("client-surface", {"api"}),
    "alembic": ("migration-data", {"data-model"}),
    "prisma": ("migration-data", {"data-model"}),
    "sqlalchemy": ("migration-data", {"data-model"}),
    "typeorm": ("migration-data", {"data-model"}),
    "drizzle": ("migration-data", {"data-model"}),
    "celery": ("service-layer", {"shared-service"}),
    "sidekiq": ("service-layer", {"shared-service"}),
    "passport": ("security-auth", {"auth"}),
    "authlib": ("security-auth", {"auth"}),
    "jsonwebtoken": ("security-auth", {"auth"}),
    "devise": ("security-auth", {"auth"}),
}

BASE_SENSITIVE = [
    ".github/workflows", "auth", "permission", "secret", "credential",
    "migration", "migrations", "schema",
]
ADVISORY_DEFAULTS = {
    "auth", "permission", "security", "secret", "production",
    "migration", "migrations", "schema", "shared",
}

ECOSYSTEM_DEFAULTS = {
    "go": {"focused": "go test ./<package>/...", "broad": "go test ./...", "build": "go build ./..."},
    "rust": {"focused": "cargo test <target>", "broad": "cargo test", "build": "cargo build"},
    "java": {"focused": "mvn -Dtest=<target> test", "broad": "mvn test", "build": "mvn -q compile"},
    "php": {"focused": "vendor/bin/phpunit --filter <target>", "broad": "vendor/bin/phpunit"},
    "ruby": {"focused": "bundle exec rspec <target>", "broad": "bundle exec rspec"},
}

CI_RUN_RE = re.compile(r"^\s*(?:-\s*)?run:\s*(?P<cmd>.+)$", re.MULTILINE)
CI_TEST_HINTS = ("test", "pytest", "vitest", "jest", "go test", "cargo test", "rspec", "phpunit")
CI_BUILD_HINTS = ("build", "tsc", "compile", "typecheck", "type-check", "lint")
# Attribute a CI command to an ecosystem so commands never cross scopes.
CI_ECOSYSTEM_TOKENS = {
    "node": ("npm ", "npx ", "yarn ", "pnpm ", "vitest", "jest", "tsc", "playwright"),
    "python": ("python ", "python3 ", "pytest", "ruff", "mypy", "pip ", "poetry ", "tox"),
    "go": ("go test", "go build", "go vet", "golangci"),
    "rust": ("cargo ",),
    "java": ("mvn ", "gradle ", "./gradlew"),
    "php": ("composer ", "phpunit"),
    "ruby": ("bundle ", "rspec", "rake "),
}


def safe_read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def iter_marker_files(root: Path) -> list[Path]:
    """Breadth-limited scan; monorepo packages live shallow by convention."""
    found: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.name not in MARKERS:
            continue
        relative = path.relative_to(root)
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        if len(relative.parts) > MAX_SCAN_DEPTH:
            continue
        found.append(path)
    return sorted(found)


def detect_signals(text: str) -> set[tuple[str, frozenset]]:
    lowered = text.lower()
    return {
        (pack, frozenset(domains))
        for token, (pack, domains) in FRAMEWORK_SIGNALS.items()
        if token in lowered
    }


def node_commands(package: dict) -> dict:
    """Map npm scripts onto verify slots. Unknown scripts are ignored."""
    scripts = package.get("scripts") or {}
    verify: dict = {}
    for slot, candidates in (
        ("focused", ["test:unit", "test"]),
        ("build", ["build", "compile", "typecheck"]),
        ("broad", ["test:ci", "test:all"]),
    ):
        for name in candidates:
            if name in scripts:
                verify[slot] = f"npm run {name}"
                break
    opt_in: dict = {}
    for label, names in (
        ("coverage", ["test:coverage", "coverage"]),
        ("e2e", ["e2e", "test:e2e", "playwright"]),
    ):
        for name in names:
            if name in scripts:
                opt_in[label] = f"npm run {name}"
                break
    if opt_in:
        verify["opt_in"] = opt_in
    # A focused slot that runs the whole suite is not focused.
    if verify.get("focused") == "npm run test" and "test:unit" not in scripts:
        verify["focused"] = "npm run test -- <target>"
    return verify


def python_commands(root: Path, package_dir: Path) -> dict:
    verify: dict = {}
    if (package_dir / "tests").exists() or (root / "tests").exists():
        verify["focused"] = "python -m pytest <target> -q"
        verify["broad"] = "python -m pytest -q"
    if (root / "ruff.toml").exists() or (root / ".ruff.toml").exists():
        verify["build"] = "ruff check ."
    elif (root / "mypy.ini").exists() or (root / ".mypy.ini").exists():
        verify["build"] = "mypy ."
    return verify


def commands_from_ci(root: Path) -> dict[str, dict]:
    """CI files record what the project actually runs. Highest confidence.

    Commands are bucketed by ecosystem so a Node lint step never lands in a
    Python scope, and vice versa.
    """
    workflows_dir = root / ".github" / "workflows"
    if not workflows_dir.exists():
        return {}
    buckets: dict[str, dict] = {}
    for workflow in sorted(workflows_dir.glob("*.y*ml")):
        for match in CI_RUN_RE.finditer(safe_read(workflow)):
            command = match.group("cmd").strip().strip("|>").strip()
            if not command or command.startswith("${{") or "\n" in command:
                continue
            lowered = command.lower()
            ecosystem = ci_ecosystem(lowered)
            if ecosystem is None:
                continue
            slot = None
            if any(hint in lowered for hint in CI_TEST_HINTS):
                slot = "broad"
            elif any(hint in lowered for hint in CI_BUILD_HINTS):
                slot = "build"
            if slot:
                buckets.setdefault(ecosystem, {}).setdefault(slot, command)
    return buckets


def ci_ecosystem(lowered: str) -> str | None:
    """Attribute a CI command to an ecosystem, or None when ambiguous."""
    for ecosystem, tokens in CI_ECOSYSTEM_TOKENS.items():
        if any(token in lowered for token in tokens):
            return ecosystem
    return None


def build_scopes(root: Path) -> tuple[list[dict], list[str], set[str]]:
    scopes: list[dict] = []
    gaps: list[str] = []
    domains: set[str] = set()
    seen: set[str] = set()
    ci = commands_from_ci(root)

    for marker in iter_marker_files(root):
        ecosystem, base_id, persona = MARKERS[marker.name]
        package_dir = marker.parent
        relative_dir = package_dir.relative_to(root).as_posix() or "."
        scope_id = base_id if relative_dir == "." else f"{base_id}-{package_dir.name}"
        scope_id = re.sub(r"[^a-z0-9-]+", "-", scope_id.lower()).strip("-")
        if scope_id in seen:
            continue
        seen.add(scope_id)

        if ecosystem == "node":
            try:
                package = json.loads(safe_read(marker) or "{}")
            except json.JSONDecodeError:
                package = {}
            verify = node_commands(package)
            signals = detect_signals(json.dumps(package))
        elif ecosystem == "python":
            verify = python_commands(root, package_dir)
            signals = detect_signals(safe_read(marker))
        else:
            verify = dict(ECOSYSTEM_DEFAULTS.get(ecosystem, {}))
            signals = detect_signals(safe_read(marker))

        for slot, value in ci.get(ecosystem, {}).items():
            verify.setdefault(slot, value)

        packs = {persona, "validation-reviewer"}
        for pack, pack_domains in signals:
            packs.add(pack)
            domains |= set(pack_domains)

        if not verify.get("focused"):
            gaps.append(f"{scope_id}: no focused check detected; record a manual check or add one")

        scopes.append(
            {
                "id": scope_id,
                "description": f"{ecosystem} sources under {relative_dir}",
                "paths": [relative_dir],
                "verify": verify,
                "personas": sorted(packs),
            }
        )

    scopes.append(
        {
            "id": "workflow-only",
            "description": "Agent rules, skills, docs, repository process",
            "paths": [".claude", ".codex", ".agents", "AGENTS.md", "CLAUDE.md"],
            "verify": {"focused": "validate_workflow.py"},
            "personas": ["workflow-maintainer", "validation-reviewer"],
        }
    )
    if not seen:
        gaps.append("no language manifest found; scopes fall back to the generic profile")
    if any((root / marker).exists() for marker in MONOREPO_MARKERS):
        gaps.append("monorepo markers found; confirm each package is a real ownership boundary")
    return scopes, gaps, domains


def existing_paths(root: Path, entries: list[str]) -> list[str]:
    return [entry for entry in entries if (root / entry).exists()]


def to_yaml(data, indent: int = 0) -> str:
    pad = " " * indent
    lines: list[str] = []
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, (dict, list)) and value:
                lines.append(f"{pad}{key}:")
                lines.append(to_yaml(value, indent + 2))
            elif isinstance(value, (dict, list)):
                lines.append(f"{pad}{key}: {{}}" if isinstance(value, dict) else f"{pad}{key}: []")
            else:
                lines.append(f"{pad}{key}: {format_scalar(value)}")
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                rendered = to_yaml(item, indent + 2).splitlines()
                lines.append(f"{pad}- {rendered[0].strip()}")
                lines.extend(rendered[1:])
            else:
                lines.append(f"{pad}- {format_scalar(item)}")
    return "\n".join(line for line in lines if line.strip())


def format_scalar(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return '""'
    text = str(value)
    if text == "" or any(char in text for char in ":#{}[],&*?|<>=!%@`") or text != text.strip():
        return '"' + text.replace('"', '\\"') + '"'
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Detect the project stack and draft a workflow profile.")
    parser.add_argument("--root", help="Project root. Defaults to auto-detection.")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of YAML.")
    parser.add_argument("--report-only", action="store_true", help="Print the gap report and exit.")
    args = parser.parse_args()

    root = Path(args.root).resolve() if args.root else find_project_root()
    scopes, gaps, domains = build_scopes(root)

    for scope in scopes:
        scope["paths"] = existing_paths(root, scope["paths"]) or ["."]

    draft = {
        "schema": 1,
        "project": {
            "name": root.name,
            "python": "auto",
            "plan_dir": "plan",
            "issues_dir": "issues",
            "artifacts_dir": "tmp/agent-artifacts",
        },
        "scopes": scopes,
        "contracts": {"domains": sorted(domains or {"api", "auth", "data-model", "shared-service"})},
        "sensitive_paths": sorted(set(BASE_SENSITIVE)),
        "delegation": {
            "deep_key_prefixes": [],
            "advisory_risk_tokens": sorted(ADVISORY_DEFAULTS),
        },
        "language": {"artifacts": "english"},
    }

    if args.report_only:
        print("Detection gaps:" if gaps else "Detection gaps: none")
        for gap in gaps:
            print(f"- {gap}")
        return 0

    print(json.dumps(draft, indent=2) if args.json else to_yaml(draft))
    if gaps:
        print("\n# Detection gaps (resolve before executing a workflow run):", file=sys.stderr)
        for gap in gaps:
            print(f"#   - {gap}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
