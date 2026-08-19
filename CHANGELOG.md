# Changelog

## 1.0.0

First open-source release, extracted from a private project workflow and made
project-agnostic.

Added:

- `.vibestack/profile.yml` schema v1. Scopes, verification commands, contract
  domains, sensitive paths, delegation tuning, and artifact language all resolve
  from the profile instead of being hardcoded.
- `profile.py`: profile loader with a bundled YAML-subset parser, so the skill
  has no third-party Python dependencies.
- `detect_stack.py`: stack detection across Node, Python, Go, Rust, Java, PHP,
  and Ruby, plus monorepo markers. CI workflow files are weighted highest
  because they record what a project actually runs. Commands are bucketed by
  ecosystem so a Node lint step never lands in a Python scope.
- `validate_profile.py`: schema, path-existence, and command-shape validation.
  Rejects destructive verify commands and any opt-in check that also runs by
  default.
- `vibestack-adopt` skill for one-time project onboarding.
- `references/model-adaptation.md`: capability-tier guidance (frontier,
  balanced, fast) mapped to workflow stages, written without pinning model ids.
- `install.sh` for Claude Code, Codex, and generic agent layouts.
- Claude Code plugin and marketplace manifests.

Changed:

- Both skills set `disable-model-invocation: true`. The workflow activates only
  when invoked by name.
- The fixed seven-scope taxonomy is gone. Scopes come from the profile, and the
  eight per-scope CSV templates collapse into one template rendered per scope.
- `persona-packs.md`: `backend-api`, `user-frontend`, and `backoffice-frontend`
  became `service-layer`, `client-surface`, and `admin-surface`, parameterized by
  the project map. Added `stack-native` as the fallback for technologies without
  a dedicated pack.
- `project-map.md` and `test-map.md` became templates; adopt generates the real
  files into `.vibestack/`.
- `testing-policy.md` derives its matrix from the profile and requires an
  explicit reason when a scope has no focused check.
- `contract-checklists.md` sections are gated on declared contract domains.
- Delegation uses a host-agnostic capability probe instead of assuming one
  agent's tool discovery.
- Environment variables renamed from `PROMPTRANKS_WORKFLOW_*` to
  `VIBESTACK_WORKFLOW_*`.
- The Python interpreter resolves through the profile with a
  `.venv` → `python3` → `python` fallback chain.
- The Stop hook is opt-in via `install.sh --with-hooks` and is never wired into
  a host's settings automatically.

Removed:

- `validate_mirror_entrypoints`: the package installs rather than mirrors.
- `validate_frontend_fast_gate_templates`: one project's frontend cost policy,
  replaced by the generic `verify.opt_in` rule in `validate_profile.py`.
- Hardcoded references to a specific framework, migration tool, task queue,
  object store, test runner, container setup, and deployment script.
