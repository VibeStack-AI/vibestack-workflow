---
name: vibestack-adopt
description: >-
  Onboard vibestack-workflow into the current repository: detect the stack,
  write .vibestack/profile.yml, and generate the project map and test map.
  Run once per project, and again when the build or test setup changes.
disable-model-invocation: true
argument-hint: "[--dry-run]"
license: MIT
metadata:
  version: "1.0.0"
  upstream: "https://github.com/VibeStack-AI/vibestack-workflow"
---

# Adopt VibeStack Workflow

Produce a project profile so `/vibestack-workflow` can run against this
repository. Everything project-specific lives in `.vibestack/`; the skill itself
stays project-agnostic.

## Steps

1. Run detection and read the gap report.

   ```bash
   python <skill>/scripts/detect_stack.py > /tmp/vibestack-draft.yml
   python <skill>/scripts/detect_stack.py --report-only
   ```

2. Read the repository before trusting the draft. Inspect the entrypoints, the
   route or handler registry, shared services, test layout, and CI
   configuration for every detected scope. Detection proposes; reading
   confirms.

3. Resolve every reported gap. Ask the user only about decisions that cannot be
   discovered from the repository:

   - Which scopes are meaningfully separate ownership boundaries, rather than
     just separate directories.
   - Which verification command is authoritative when several exist.
   - Which paths must always stay in the main session.
   - Whether workflow artifacts are English-only or match the repo language.

   State a safe default and continue when the answer is discoverable.

4. Write `.vibestack/profile.yml`. Keep it minimal: record only values that
   differ from `profiles/generic.yml`. Set `extends:` when a bundled preset
   fits.

5. Generate the two project-specific references from the templates:

   - `.vibestack/project-map.md` from `references/project-map-template.md`
   - `.vibestack/test-map.md` from `references/test-map-template.md`

   Fill them with real paths you have verified exist. An entry pointing at a
   missing file is worse than no entry.

6. Validate.

   ```bash
   python <skill>/scripts/validate_profile.py
   python <skill>/scripts/workflow_check.py --self-test
   ```

7. Add `plan/` and `issues/` to the repository `.gitignore` if absent.

8. Offer, but do not silently write, a short pointer for `AGENTS.md` and
   `CLAUDE.md` telling other agents that the profile exists and when to invoke
   `/vibestack-workflow`.

## Rules

- `--dry-run` prints the profile and both references without writing anything.
- Never invent a verification command. If a scope has no automated check, leave
  `verify.focused` empty and record the repeatable manual check in the test map.
- Never copy paths from another project. Every path must exist in this repo.
- Do not create scopes that only restate directory names. A scope is an
  ownership and verification boundary.
- Mark expensive checks under `verify.opt_in` so they do not run by default.
  `validate_profile.py` rejects a command that is both opt-in and a default.
