# vibestack-workflow

An explicit **plan → issue CSV → verified execution** workflow for coding
agents. It adapts to any codebase through a detected project profile, and it
never activates on its own.

MIT licensed. No third-party Python dependencies.

## Why

Agents drift from the request, skip verification, and report "done" on the
happy path. This skill makes the loop auditable:

- A **plan** with objective gates, not vibes. It fails validation until the
  outcome, contracts, approach, tests, and rollback path are concrete.
- An **issue CSV** where a row cannot be marked `DONE` without recorded passing
  evidence, an explicit manual-evidence string, or a logged waiver with a
  reason.
- An **event log** of every status transition, so a run is reconstructable.
- **Delegation safety**: rows are only parallelized when their files and
  contract domains are provably disjoint.

It runs only when you invoke it. `disable-model-invocation: true` means the
model cannot decide to start a heavyweight workflow on your behalf.

## Install

### Claude Code plugin

```
/plugin marketplace add VibeStack-AI/vibestack-workflow
/plugin install vibestack@vibestack
/vibestack:adopt
```

### Into a repository (Claude Code, Codex, or generic agents)

```bash
git clone https://github.com/VibeStack-AI/vibestack-workflow
./vibestack-workflow/install.sh --target /path/to/repo --agents all
```

Then inside that repository, run `/vibestack-adopt` once.

`--agents` accepts `claude`, `codex`, `agents`, or `all`. The installer skips
anything already present unless you pass `--force`, and it never edits your
settings files.

## How it adapts

`/vibestack-adopt` detects your stack and writes three files:

| File | Contents |
|---|---|
| `.vibestack/profile.yml` | Scopes, verification commands, sensitive paths, contract domains |
| `.vibestack/project-map.md` | Where things live and which contracts must not drift |
| `.vibestack/test-map.md` | Which test proves which behavior |

Detection reads `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`,
`pom.xml`, `composer.json`, `Gemfile`, monorepo markers, and your CI workflow
files. CI files are weighted highest: they record what the project actually
runs.

Everything project-specific lives in `.vibestack/`. The skill itself ships zero
hardcoded project facts, so upgrading it never clobbers your configuration.

### Profile sketch

```yaml
schema: 1
scopes:
  - id: api
    paths: ["services/api"]
    verify:
      focused: "pytest <target> -q"
      broad: "pytest -q"
      build: "ruff check ."
    personas: [service-layer, validation-reviewer]
  - id: web
    paths: ["apps/web"]
    verify:
      focused: "npm run test:unit"
      build: "npm run build"
      opt_in:                      # expensive: never runs by default
        coverage: "npm run test:coverage"
        e2e: "npm run e2e"
    personas: [client-surface, validation-reviewer]
sensitive_paths: ["services/api/auth", "migrations"]
```

`verify.opt_in` is the cost gate: those commands run only when you ask, or when
an approved plan selects them for a critical flow. `validate_profile.py` rejects
a profile that lists the same command as both opt-in and default.

## Usage

```
/vibestack-workflow standard add rate limiting to the public API
```

Modes, lightest first: `fast`, `standard`, `prd-strict`. `prd-strict` is never
selected automatically.

## What ships

```
skills/workflow/     SKILL.md, 33 scripts, 12 references, plan and CSV templates,
                     bundled profile presets, optional Stop hook
skills/adopt/        The onboarding skill
dist/codex/          Codex agent manifest (implicit invocation disabled)
tests/               Test suite for the scripts, profile, and detection
```

## Requirements

Python 3.10 or newer. Optional: `git` for worker-scope validation, `rg` for the
artifact language scan.

## Development

```bash
python -m pytest tests -q
python skills/workflow/scripts/validate_workflow.py
```

## License

MIT. See [LICENSE](LICENSE).
