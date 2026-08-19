#!/usr/bin/env bash
# Install vibestack-workflow skills into a target repository.
set -euo pipefail

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET=""
AGENTS="claude"
WITH_HOOKS=0
FORCE=0

usage() {
  cat <<'EOF'
Usage: install.sh --target <repo> [--agents claude|codex|agents|all]
                  [--with-hooks] [--force]

  --target      Repository to install into. Required.
  --agents      Which agent layouts to populate. Default: claude
  --with-hooks  Also copy the optional Stop hook. You wire it up yourself.
  --force       Overwrite an existing installation.

Installs:
  <layout>/skills/vibestack-workflow/
  <layout>/skills/vibestack-adopt/

Then run /vibestack-adopt inside the target repository.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --target) TARGET="${2:-}"; shift 2 ;;
    --agents) AGENTS="${2:-}"; shift 2 ;;
    --with-hooks) WITH_HOOKS=1; shift ;;
    --force) FORCE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "error: unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

[ -n "$TARGET" ] || { echo "error: --target is required" >&2; exit 2; }
[ -d "$TARGET" ] || { echo "error: target is not a directory: $TARGET" >&2; exit 2; }

case "$AGENTS" in
  claude) LAYOUTS=".claude" ;;
  codex)  LAYOUTS=".codex" ;;
  agents) LAYOUTS=".agents" ;;
  all)    LAYOUTS=".claude .codex .agents" ;;
  *) echo "error: unknown --agents value: $AGENTS" >&2; exit 2 ;;
esac

install_one() {
  base="$1"; src="$2"; name="$3"
  dest="$TARGET/$base/skills/$name"
  if [ -e "$dest" ] && [ "$FORCE" -eq 0 ]; then
    echo "skip (exists): $base/skills/$name"
    return 0
  fi
  rm -rf "$dest"
  mkdir -p "$(dirname "$dest")"
  cp -R "$SOURCE_DIR/skills/$src" "$dest"
  find "$dest" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
  find "$dest" -name '*.pyc' -delete 2>/dev/null || true
  echo "installed: $base/skills/$name"
}

for base in $LAYOUTS; do
  install_one "$base" workflow vibestack-workflow
  install_one "$base" adopt vibestack-adopt
  if [ "$base" = ".codex" ]; then
    mkdir -p "$TARGET/.codex/skills/vibestack-workflow/agents"
    cp "$SOURCE_DIR/dist/codex/agents/openai.yaml" \
       "$TARGET/.codex/skills/vibestack-workflow/agents/openai.yaml"
  fi
done

mkdir -p "$TARGET/.vibestack"

if [ "$WITH_HOOKS" -eq 1 ]; then
  cp "$SOURCE_DIR/skills/workflow/hooks/workflow-stop-check.py" "$TARGET/.vibestack/"
  echo "installed: .vibestack/workflow-stop-check.py"
  echo "  wire it into your host agent's Stop hook yourself; this script does not"
  echo "  edit your settings files."
fi

if [ -f "$TARGET/.gitignore" ]; then
  for entry in "plan/" "issues/"; do
    if ! grep -qxF "$entry" "$TARGET/.gitignore"; then
      printf '%s\n' "$entry" >> "$TARGET/.gitignore"
      echo "gitignore: added $entry"
    fi
  done
fi

echo
echo "Next: run /vibestack-adopt in $TARGET to generate .vibestack/profile.yml"
