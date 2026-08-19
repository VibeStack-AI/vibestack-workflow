#!/usr/bin/env python3
"""Validate a workflow profile against the schema and the real filesystem."""

from __future__ import annotations

import argparse
import shlex
import sys
from pathlib import Path

from profile import CURRENT_PROFILE_SCHEMA, Profile, ProfileError, load_profile

VERIFY_SLOTS = {"focused", "broad", "build", "opt_in"}
SCOPE_ID_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789-")
RESERVED_SCOPE_IDS = {"none", "all"}
DESTRUCTIVE_TOKENS = ("rm -rf", "sudo ", "git push", "git reset --hard", "drop database", "mkfs")


def check_command(scope_id: str, slot: str, command: str) -> list[str]:
    """Catch shape problems that would otherwise fail only at execution time."""
    issues: list[str] = []
    try:
        parts = shlex.split(command)
    except ValueError as exc:
        return [f"{scope_id}.{slot}: command is not parseable: {exc}"]
    if not parts:
        issues.append(f"{scope_id}.{slot}: command is empty after parsing")
    lowered = command.lower()
    for token in DESTRUCTIVE_TOKENS:
        if token in lowered:
            issues.append(f"{scope_id}.{slot}: destructive command is not allowed in a verify slot")
            break
    if "<" in command and ">" in command and slot != "focused":
        issues.append(f"{scope_id}.{slot}: unresolved placeholder in a non-focused command: {command}")
    return issues


def validate(profile: Profile) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    data = profile.data

    schema = data.get("schema", CURRENT_PROFILE_SCHEMA)
    if not isinstance(schema, int) or schema > CURRENT_PROFILE_SCHEMA:
        errors.append(f"schema {schema} is newer than supported {CURRENT_PROFILE_SCHEMA}")

    scopes = data.get("scopes") or []
    if not scopes:
        errors.append("profile declares no scopes")
    seen: set[str] = set()

    for index, scope in enumerate(scopes):
        scope_id = str(scope.get("id", "")).strip()
        if not scope_id:
            errors.append(f"scopes[{index}]: missing id")
            continue
        if set(scope_id) - SCOPE_ID_CHARS:
            errors.append(f"{scope_id}: id must use lower-case letters, digits, and hyphens")
        if scope_id in RESERVED_SCOPE_IDS:
            errors.append(f"{scope_id}: reserved scope id")
        if scope_id in seen:
            errors.append(f"{scope_id}: duplicate scope id")
        seen.add(scope_id)

        paths = scope.get("paths") or []
        if not paths:
            errors.append(f"{scope_id}: declares no paths")
        for entry in paths:
            if not (profile.root / str(entry)).exists():
                errors.append(f"{scope_id}: path does not exist: {entry}")

        verify = scope.get("verify") or {}
        for slot in verify:
            if slot not in VERIFY_SLOTS:
                errors.append(f"{scope_id}: unknown verify slot: {slot}")
        for slot in ("focused", "broad", "build"):
            command = str(verify.get(slot, "") or "")
            if command:
                errors.extend(check_command(scope_id, slot, command))
        if not str(verify.get("focused", "") or ""):
            warnings.append(
                f"{scope_id}: no focused check; the plan must record a repeatable manual check and why"
            )

        # An opt-in check that also runs by default defeats the purpose.
        for label, command in (verify.get("opt_in") or {}).items():
            for slot in ("focused", "broad", "build"):
                if command and command == verify.get(slot):
                    errors.append(
                        f"{scope_id}: opt-in check '{label}' is also the default {slot} check; "
                        "opt-in checks must not run by default"
                    )

        for pack in scope.get("personas") or []:
            if not str(pack).strip():
                errors.append(f"{scope_id}: personas contains an empty entry")

    domains = set((data.get("contracts") or {}).get("domains") or [])
    if not domains:
        errors.append("contracts.domains is empty")
    if "none" in domains:
        errors.append("contracts.domains must not list 'none'; it is an implicit sentinel")

    for entry in data.get("sensitive_paths") or []:
        if not str(entry).strip():
            errors.append("sensitive_paths contains an empty entry")

    for prefix in (data.get("delegation") or {}).get("deep_key_prefixes") or []:
        if not (profile.root / str(prefix)).exists():
            warnings.append(f"delegation.deep_key_prefixes path does not exist: {prefix}")

    language = str((data.get("language") or {}).get("artifacts", "english"))
    if language not in {"english", "match-repo", "any"}:
        errors.append(f"language.artifacts must be english, match-repo, or any: {language}")

    for name in ("project-map.md", "test-map.md"):
        if not (profile.root / ".vibestack" / name).exists():
            warnings.append(f".vibestack/{name} is missing; run the adopt skill")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the workflow profile.")
    parser.add_argument("--root", help="Project root. Defaults to auto-detection.")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors.")
    args = parser.parse_args()

    try:
        profile = load_profile(Path(args.root).resolve() if args.root else None, use_cache=False)
    except ProfileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if profile.is_default:
        print("warning: no .vibestack/profile.yml found; validating the bundled generic profile")

    errors, warnings = validate(profile)
    for warning in warnings:
        print(f"warning: {warning}")
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors or (args.strict and warnings):
        return 1
    print(f"profile validation passed ({len(profile.scope_ids())} scopes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
