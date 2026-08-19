#!/usr/bin/env python3
"""Load, merge, and expose the host project's workflow profile.

Zero third-party dependencies: the profile is a small YAML subset
(nested maps, lists of scalars, lists of maps, quoted or bare scalars).
PyYAML is used when importable, otherwise the bundled parser runs.
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

CURRENT_PROFILE_SCHEMA = 1
PROFILE_RELATIVE_PATH = Path(".vibestack") / "profile.yml"
BUNDLED_PROFILES_DIRNAME = "profiles"
GENERIC_PROFILE_NAME = "generic.yml"

_SCALAR_TRUE = {"true", "yes", "on"}
_SCALAR_FALSE = {"false", "no", "off"}
_INT_RE = re.compile(r"^-?\d+$")


class ProfileError(ValueError):
    """Raised when a profile cannot be read or fails schema validation."""


def _strip_comment(line: str) -> str:
    """Remove a trailing comment that is not inside quotes."""
    out: list[str] = []
    quote: str | None = None
    for index, char in enumerate(line):
        if quote:
            out.append(char)
            if char == quote and line[index - 1] != "\\":
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
            out.append(char)
            continue
        if char == "#" and (not out or out[-1].isspace()):
            break
        out.append(char)
    return "".join(out).rstrip()


def _scalar(raw: str):
    value = raw.strip()
    if not value:
        return ""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    lowered = value.lower()
    if lowered in _SCALAR_TRUE:
        return True
    if lowered in _SCALAR_FALSE:
        return False
    if lowered in ("null", "~"):
        return None
    if _INT_RE.match(value):
        return int(value)
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        return [_scalar(item) for item in inner.split(",")] if inner else []
    return value


def _parse_literal(lines, start: int, indent: int) -> tuple[str, int]:
    collected: list[str] = []
    index = start
    while index < len(lines):
        _, line_indent, text = lines[index]
        if line_indent < indent:
            break
        collected.append(" " * (line_indent - indent) + text)
        index += 1
    return "\n".join(collected), index


def _parse_mapping_entry(lines, index: int, indent: int, target: dict) -> int:
    line_no, _, text = lines[index]
    if ":" not in text:
        raise ProfileError(f"line {line_no}: expected 'key: value'")
    key, _, rest = text.partition(":")
    key = key.strip()
    stripped = rest.strip()
    if stripped in ("|", ">"):
        block, index = _parse_literal(lines, index + 1, indent + 2)
        target[key] = block
        return index
    if stripped:
        target[key] = _scalar(rest)
        return index + 1
    value, index = _parse_block(lines, index + 1, indent + 2)
    target[key] = value
    return index


def _parse_block(lines, start: int, indent: int):
    """Parse one indentation block. Returns (value, next_index)."""
    if start >= len(lines):
        return {}, start
    _, _, first_text = lines[start]
    is_list = first_text.startswith("- ") or first_text == "-"
    container: list | dict = [] if is_list else {}
    index = start

    while index < len(lines):
        line_no, line_indent, text = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise ProfileError(f"line {line_no}: unexpected indentation")

        if isinstance(container, list):
            if not (text.startswith("- ") or text == "-"):
                break
            item_text = text[2:].strip() if text.startswith("- ") else ""
            if not item_text:
                value, index = _parse_block(lines, index + 1, indent + 2)
                container.append(value)
                continue
            if ":" in item_text:
                entry: dict = {}
                key, _, rest = item_text.partition(":")
                if rest.strip():
                    entry[key.strip()] = _scalar(rest)
                    index += 1
                else:
                    nested, index = _parse_block(lines, index + 1, indent + 4)
                    entry[key.strip()] = nested
                # Absorb the remaining keys of this list entry.
                while index < len(lines) and lines[index][1] == indent + 2:
                    index = _parse_mapping_entry(lines, index, indent + 2, entry)
                container.append(entry)
                continue
            container.append(_scalar(item_text))
            index += 1
            continue

        if text.startswith("- "):
            break
        index = _parse_mapping_entry(lines, index, indent, container)
    return container, index


def parse_yaml_subset(text: str) -> dict:
    lines: list[tuple[int, int, str]] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        clean = _strip_comment(raw)
        if not clean.strip():
            continue
        if clean.lstrip().startswith("---"):
            continue
        lines.append((line_no, len(clean) - len(clean.lstrip()), clean.strip()))
    if not lines:
        return {}
    value, _ = _parse_block(lines, 0, lines[0][1])
    if not isinstance(value, dict):
        raise ProfileError("profile root must be a mapping")
    return value


def load_yaml(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
    except ImportError:
        return parse_yaml_subset(text)
    loaded = yaml.safe_load(text) or {}
    if not isinstance(loaded, dict):
        raise ProfileError(f"{path}: profile root must be a mapping")
    return loaded


def deep_merge(base: dict, override: dict) -> dict:
    """Override wins. Lists replace wholesale; maps merge key by key.

    Lists replace rather than concatenate so a project can narrow
    sensitive_paths or scopes instead of only ever adding to them.
    """
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def bundled_profiles_dir() -> Path:
    """Presets ship inside the skill so they survive any install layout."""
    return Path(__file__).resolve().parents[1] / BUNDLED_PROFILES_DIRNAME


def find_project_root(start: Path | None = None) -> Path:
    path = (start or Path.cwd()).resolve()
    for candidate in [path, *path.parents]:
        if (candidate / PROFILE_RELATIVE_PATH).exists():
            return candidate
    for candidate in [path, *path.parents]:
        if (candidate / ".git").exists():
            return candidate
    return path


class Profile:
    """Read-only accessor. Every project-specific fact resolves here."""

    def __init__(self, data: dict, root: Path, source: Path | None):
        self.data = data
        self.root = root
        self.source = source

    @property
    def is_default(self) -> bool:
        return self.source is None

    def scope_ids(self) -> list[str]:
        return [str(item.get("id")) for item in self.data.get("scopes", []) if item.get("id")]

    def scopes(self) -> list[dict]:
        return list(self.data.get("scopes", []))

    def scope(self, scope_id: str) -> dict:
        for item in self.data.get("scopes", []):
            if str(item.get("id")) == scope_id:
                return item
        known = ", ".join(self.scope_ids()) or "none"
        raise ProfileError(f"unknown scope: {scope_id}; known scopes: {known}")

    def verify_command(self, scope_id: str, kind: str) -> str:
        return str((self.scope(scope_id).get("verify") or {}).get(kind, "") or "")

    def opt_in_commands(self, scope_id: str) -> dict:
        return dict((self.scope(scope_id).get("verify") or {}).get("opt_in", {}) or {})

    def sensitive_paths(self) -> set[str]:
        return {str(item) for item in self.data.get("sensitive_paths", [])}

    def contract_domains(self) -> set[str]:
        domains = {str(item) for item in (self.data.get("contracts") or {}).get("domains", [])}
        return domains | {"none"}

    def deep_key_prefixes(self) -> tuple[str, ...]:
        delegation = self.data.get("delegation") or {}
        return tuple(str(item) for item in delegation.get("deep_key_prefixes", []))

    def advisory_risk_tokens(self) -> set[str]:
        delegation = self.data.get("delegation") or {}
        return {str(item) for item in delegation.get("advisory_risk_tokens", [])}

    def python_executable(self) -> str:
        """Resolve the interpreter: explicit -> .venv -> python3 -> python."""
        declared = str((self.data.get("project") or {}).get("python", "auto") or "auto")
        if declared != "auto":
            return declared
        venv = self.root / ".venv" / "bin" / "python"
        if venv.exists():
            return str(venv)
        return shutil.which("python3") or shutil.which("python") or "python3"

    def plans_dir(self) -> Path:
        override = os.environ.get("VIBESTACK_WORKFLOW_PLAN_DIR")
        if override:
            return Path(override)
        return self.root / str((self.data.get("project") or {}).get("plan_dir", "plan"))

    def issues_dir(self) -> Path:
        override = os.environ.get("VIBESTACK_WORKFLOW_ISSUES_DIR")
        if override:
            return Path(override)
        return self.root / str((self.data.get("project") or {}).get("issues_dir", "issues"))

    def artifact_language(self) -> str:
        return str((self.data.get("language") or {}).get("artifacts", "english"))

    def requires_english_artifacts(self) -> bool:
        return self.artifact_language() == "english"


_CACHE: dict[str, Profile] = {}


def load_profile(root: Path | None = None, *, use_cache: bool = True) -> Profile:
    override_path = os.environ.get("VIBESTACK_WORKFLOW_PROFILE")
    root = root or find_project_root()
    cache_key = f"{root}|{override_path or ''}"
    if use_cache and cache_key in _CACHE:
        return _CACHE[cache_key]

    generic = load_yaml(bundled_profiles_dir() / GENERIC_PROFILE_NAME)
    project_path = Path(override_path) if override_path else root / PROFILE_RELATIVE_PATH

    if not project_path.exists():
        profile = Profile(generic, root, source=None)
        _CACHE[cache_key] = profile
        return profile

    project = load_yaml(project_path)
    schema = project.get("schema", CURRENT_PROFILE_SCHEMA)
    if not isinstance(schema, int) or schema > CURRENT_PROFILE_SCHEMA:
        raise ProfileError(
            f"{project_path}: profile schema {schema} is newer than supported schema "
            f"{CURRENT_PROFILE_SCHEMA}; upgrade the workflow scripts"
        )
    extends = project.get("extends")
    if extends:
        preset_path = bundled_profiles_dir() / str(extends)
        if not preset_path.exists():
            raise ProfileError(f"{project_path}: unknown preset in extends: {extends}")
        generic = deep_merge(generic, load_yaml(preset_path))

    profile = Profile(deep_merge(generic, project), root, source=project_path)
    _CACHE[cache_key] = profile
    return profile
