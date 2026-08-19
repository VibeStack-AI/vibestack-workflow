#!/usr/bin/env python3
"""Shared helpers for repo-local plan scripts."""

from __future__ import annotations

import re
import csv
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime
from io import StringIO
from pathlib import Path

CJK_RE = re.compile(
    r"[\u3000-\u303f\uff00-\uffef\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
    r"\U00020000-\U0002ebef]"
)
NOTE_FIELD_RE = re.compile(r"(?:^|;\s*)(?P<key>[^:;]+):\s*(?P<value>[^;]*)")
PLACEHOLDER_TOKEN_RE = re.compile(r"<(?P<value>[^>\n]+)>")
TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")
_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_FILENAME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*\.md$"
)
_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}$")
LOCK_TIMEOUT_SECONDS = 30
LOCK_STALE_SECONDS = int(os.environ.get("VIBESTACK_WORKFLOW_LOCK_STALE_SECONDS", "600"))

# Canonical issue CSV Notes micro-format. Keys are fixed; values must not
# contain ';' (the segment separator). Free prose lives in trailing segments
# or under 'Free notes'.
NOTES_FIELD_ORDER = [
    "Requirements",
    "Figma",
    "Role owner",
    "Review personas",
    "Persona packs",
    "Contract domains",
    "Delegation",
    "Acceptance evidence",
    "Worker evidence",
    "Score source",
    "Free notes",
]
def _profile():
    """Late import so plan_utils stays importable without a profile on disk."""
    from profile import load_profile

    return load_profile()


def allowed_contract_domains() -> set[str]:
    """Contract domains declared by the host project profile."""
    return _profile().contract_domains()


def sensitive_path_tokens() -> set[str]:
    """Paths whose changes always require main-session review."""
    return _profile().sensitive_paths()


# Backwards-compatible module-level view. Prefer the functions above: these are
# resolved once at import time and will not see a profile written later.
try:
    ALLOWED_CONTRACT_DOMAINS = allowed_contract_domains()
    SENSITIVE_PATH_TOKENS = sensitive_path_tokens()
except Exception:  # pragma: no cover - profile is optional at import time
    ALLOWED_CONTRACT_DOMAINS = {"api", "auth", "data-model", "shared-service", "none"}
    SENSITIVE_PATH_TOKENS = set()

CURRENT_WORKFLOW_SCHEMA = "2"


def get_repo_root(start: Path | None = None) -> Path:
    """Find the project root by walking up to a profile, .git, or AGENTS.md."""
    path = (start or Path.cwd()).resolve()
    for candidate in [path, *path.parents]:
        if (candidate / ".vibestack" / "profile.yml").exists():
            return candidate
    for candidate in [path, *path.parents]:
        if (candidate / ".git").exists() or (candidate / "AGENTS.md").exists():
            return candidate
    return path


def get_script_repo_root() -> Path:
    """Project root anchored at this skill's location, independent of CWD."""
    return get_repo_root(Path(__file__))


def get_plans_dir() -> Path:
    override = os.environ.get("VIBESTACK_WORKFLOW_PLAN_DIR")
    if override:
        return Path(override)
    try:
        return _profile().plans_dir()
    except Exception:
        return get_script_repo_root() / "plan"


def get_issues_dir() -> Path:
    override = os.environ.get("VIBESTACK_WORKFLOW_ISSUES_DIR")
    if override:
        return Path(override)
    try:
        return _profile().issues_dir()
    except Exception:
        return get_script_repo_root() / "issues"


def get_assets_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "assets"


def contains_cjk(text: str) -> bool:
    return bool(CJK_RE.search(text))


def is_allowed_angle_token(value: str) -> bool:
    clean = value.strip()
    if not clean:
        return False
    if "@" in clean:
        return True
    return bool(re.fullmatch(r"[A-Z][A-Za-z0-9_,\s|]*", clean))


def unresolved_placeholders(text: str, *, include_tbd: bool = False) -> list[str]:
    placeholders: list[str] = []
    for match in PLACEHOLDER_TOKEN_RE.finditer(text):
        value = match.group("value")
        if not is_allowed_angle_token(value):
            placeholders.append(match.group(0))
    if include_tbd and re.search(r"\bTBD\b", text):
        placeholders.append("TBD")
    return placeholders


def parse_notes_fields(notes: str) -> dict[str, str]:
    return {
        match.group("key").strip(): match.group("value").strip()
        for match in NOTE_FIELD_RE.finditer(notes)
    }


def parse_notes_structured(notes: str) -> tuple[dict[str, str], list[str]]:
    """Split Notes into known structured fields and trailing prose segments.

    Segments are ';'-separated. A segment becomes a structured field only when
    its key (text before the first ':') exactly matches NOTES_FIELD_ORDER;
    everything else is preserved verbatim as trailing prose.
    """
    values: dict[str, str] = {}
    trailing: list[str] = []
    for segment in [item.strip() for item in notes.split(";") if item.strip()]:
        if ":" in segment:
            key, value = segment.split(":", 1)
            clean_key = key.strip()
            if clean_key in NOTES_FIELD_ORDER:
                values[clean_key] = value.strip()
                continue
        trailing.append(segment)
    return values, trailing


def serialize_notes_fields(values: dict[str, str], trailing: list[str] | None = None) -> str:
    """Serialize structured Notes fields in canonical order plus trailing prose."""
    for key, value in values.items():
        if key not in NOTES_FIELD_ORDER:
            raise ValueError(f"unknown Notes field: {key}")
        if ";" in value:
            raise ValueError(f"Notes field value must not contain ';': {key}")
    ordered = [f"{key}: {values[key]}" for key in NOTES_FIELD_ORDER if key in values]
    clean_trailing = [item.strip() for item in (trailing or []) if item.strip()]
    for item in clean_trailing:
        if ";" in item:
            raise ValueError("trailing Notes segments must not contain ';'")
    return "; ".join([*ordered, *clean_trailing])


def split_pipe(value: str) -> list[str]:
    return [item.strip() for item in value.split("|") if item.strip()]


def text_has_token(text: str, token: str) -> bool:
    """Match bare text tokens without accidental substring hits."""
    clean_token = token.lower().strip()
    lowered = text.lower()
    if not clean_token:
        return False
    if "/" in clean_token:
        return clean_token in lowered
    if clean_token.endswith("_"):
        return re.search(rf"(?<![a-z0-9-]){re.escape(clean_token)}", lowered) is not None
    return re.search(rf"(?<![a-z0-9_-]){re.escape(clean_token)}(?![a-z0-9_-])", lowered) is not None


def text_has_any_token(text: str, tokens: set[str] | tuple[str, ...] | list[str]) -> bool:
    return any(text_has_token(text, token) for token in tokens)


def path_has_token(path: str, token: str) -> bool:
    """Match path prefixes or path segments without camel-case substring hits."""
    clean_path = path.lower().strip()
    clean_token = token.lower().strip()
    if not clean_path or not clean_token:
        return False
    if "/" in clean_token or "." in clean_token:
        return clean_path == clean_token or clean_path.startswith(clean_token.rstrip("/") + "/")
    return clean_token in [part for part in TOKEN_SPLIT_RE.split(clean_path) if part]


def read_csv_records(path: Path, required_columns: list[str]) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != required_columns:
            raise ValueError("invalid issue CSV header")
        return [dict(row) for row in reader]


def read_csv_records_from_text(content: str, required_columns: list[str]) -> list[dict[str, str]]:
    reader = csv.DictReader(StringIO(content))
    if reader.fieldnames != required_columns:
        raise ValueError("invalid issue CSV header")
    return [dict(row) for row in reader]


def write_csv_text(rows: list[dict[str, str]], required_columns: list[str]) -> str:
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=required_columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().rstrip("\n") + "\n"


def dependency_cycles_from_rows(
    rows: list[dict[str, str]],
    *,
    id_field: str = "ID",
    dependencies_field: str = "Dependencies",
    empty_values: set[str] | None = None,
) -> list[str]:
    empty_values = empty_values or {"none"}
    graph: dict[str, list[str]] = {}
    for row in rows:
        dependencies = row[dependencies_field].strip()
        graph[row[id_field].strip()] = [] if dependencies in empty_values else split_pipe(dependencies)

    errors: list[str] = []
    visited: set[str] = set()
    active: set[str] = set()

    def visit(node: str, stack: list[str]) -> None:
        active.add(node)
        for dependency in graph.get(node, []):
            if dependency not in graph:
                continue
            if dependency in active:
                cycle_start = stack.index(dependency) if dependency in stack else 0
                errors.append("dependency cycle detected: " + " -> ".join([*stack[cycle_start:], dependency]))
                continue
            if dependency not in visited:
                visit(dependency, [*stack, dependency])
        active.remove(node)
        visited.add(node)

    for issue_id in graph:
        if issue_id not in visited:
            visit(issue_id, [issue_id])
    return sorted(set(errors))


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temp_path.write_text(content, encoding=encoding)
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def create_exclusive(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Create a new file atomically; raise FileExistsError when it exists.

    Unlike atomic_write_text, this never overwrites, so concurrent creators
    cannot silently clobber each other (closes the check-then-write race).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd, content.encode(encoding))
    finally:
        os.close(fd)


def lock_is_stale(lock_path: Path, stale_seconds: int = LOCK_STALE_SECONDS) -> bool:
    try:
        age = time.time() - lock_path.stat().st_mtime
    except FileNotFoundError:
        return False
    return age >= stale_seconds


def remove_stale_lock(lock_path: Path, stale_seconds: int = LOCK_STALE_SECONDS) -> bool:
    if not lock_is_stale(lock_path, stale_seconds):
        return False
    try:
        lock_path.unlink()
        return True
    except FileNotFoundError:
        return False


@contextmanager
def file_lock(path: Path, timeout_seconds: int = LOCK_TIMEOUT_SECONDS):
    lock_path = path.with_suffix(path.suffix + ".lock")
    start = time.monotonic()
    fd: int | None = None
    pid_token = f"{os.getpid()}\n"
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, pid_token.encode("utf-8"))
            break
        except FileExistsError:
            if remove_stale_lock(lock_path):
                continue
            if time.monotonic() - start >= timeout_seconds:
                raise TimeoutError(f"timed out waiting for lock: {lock_path}")
            time.sleep(0.1)

    # Guard against the narrow stale-removal race: another process may have
    # judged our just-created lock stale from an earlier stat and removed it.
    # Verify the lock on disk still carries our pid before doing real work.
    try:
        current = lock_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        current = ""
    if current != pid_token:
        if fd is not None:
            os.close(fd)
        raise TimeoutError(f"lock was stolen by a concurrent process: {lock_path}")

    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
        try:
            lock_path.unlink()
        except FileNotFoundError:
            pass


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug or "plan"


def validate_slug(slug: str) -> None:
    if not slug or not _NAME_RE.match(slug):
        raise ValueError(
            "Invalid slug. Use short, lower-case, hyphen-delimited names "
            "(for example, update-login-flow)."
        )


def validate_timestamp(timestamp: str) -> None:
    if not _TIMESTAMP_RE.match(timestamp):
        raise ValueError("Timestamp must be in YYYY-MM-DD_HH-mm-ss format.")


def build_plan_filename(timestamp: str, slug: str) -> str:
    validate_timestamp(timestamp)
    validate_slug(slug)
    return f"{timestamp}-{slug}.md"


def format_yaml_value(value: str) -> str:
    if value is None:
        return ""
    needs_quotes = (
        not value
        or value.strip() != value
        or "\n" in value
        or re.fullmatch(r"[-+]?\d+(?:\.\d+)?", value) is not None
        or any(ch in value for ch in (":", "#", "{", "}", "[", "]", ","))
    )
    if needs_quotes:
        escaped = value.replace('"', '\\"')
        return f'"{escaped}"'
    return value


def replace_placeholders(body: str, timestamp: str, slug: str) -> str:
    body = body.replace("issues/<YYYY-MM-DD_HH-mm-ss>-<slug>.csv", f"issues/{timestamp}-{slug}.csv")
    body = body.replace("<YYYY-MM-DD_HH-mm-ss>", timestamp)
    body = body.replace("<slug>", slug)
    return body


def validate_plan_filename(filename: str) -> None:
    if not _FILENAME_RE.match(filename):
        raise ValueError("Invalid plan filename. Expected YYYY-MM-DD_HH-mm-ss-<slug>.md.")


def parse_frontmatter(path: Path) -> dict:
    """Parse YAML frontmatter from a markdown file without reading the body."""
    with path.open("r", encoding="utf-8") as handle:
        first = handle.readline()
        if first.strip() != "---":
            raise ValueError("Frontmatter must start with '---'.")

        data: dict[str, str] = {}
        for line in handle:
            stripped = line.strip()
            if stripped == "---":
                return data
            if not stripped or stripped.startswith("#"):
                continue
            if ":" not in line:
                raise ValueError(f"Invalid frontmatter line: {line.rstrip()}")
            key, value = line.split(":", 1)
            key = key.strip()
            value = value.strip()
            if value and len(value) >= 2 and value[0] == value[-1] and value[0] in ("\"", "'"):
                value = value[1:-1]
            data[key] = value

    raise ValueError("Frontmatter must end with '---'.")


def now_timestamp() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S")


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def events_path_for(issue_csv: Path) -> Path:
    """Status-transition event log paired with an issue CSV (same stem)."""
    return issue_csv.with_name(f"{issue_csv.stem}.events.jsonl")


def append_events(path: Path, events: list[dict]) -> None:
    if not events:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(event, ensure_ascii=True, sort_keys=True) + "\n")


def read_events(path: Path) -> list[dict]:
    """Read event records, skipping blank or corrupt lines instead of failing."""
    records: list[dict] = []
    if not path.exists():
        return records
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)
    return records


def last_transitions_by_row(events: list[dict]) -> dict[str, dict]:
    """Latest event per row (events are append-ordered)."""
    latest: dict[str, dict] = {}
    for event in events:
        row = str(event.get("row", "")).strip()
        if row:
            latest[row] = event
    return latest
