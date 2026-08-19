# Verification Policy

Choose focused checks per issue row, then broaden by scope. Verification must
prove the requested behavior is complete, not only that edited files compile.

## Command Resolution

This skill ships no hardcoded test commands. Every command comes from
`.vibestack/profile.yml`:

- Focused check for a row: `scopes[<id>].verify.focused`
- Broad regression for a scope: `scopes[<id>].verify.broad`
- Compile, typecheck, or lint gate: `scopes[<id>].verify.build`

When a resolved command is empty, the plan must record why no automated check
exists for that scope and what repeatable manual check replaces it. Never
silently skip a gate because the profile left it blank.

Run `validate_profile.py` before execution. It warns for every scope with no
focused check so the gap is visible in the plan rather than at closure.

## Strong Verification Rule

Use strong verification by default for medium and complex work, shared
contracts, auth, payment, data migration, and workflow-rule changes.

Strong verification means:

- Focused tests for the changed behavior.
- Build, typecheck, or static validation for every impacted scope.
- Repeatable manual or browser checks when automated coverage is unavailable.
- Contract checks for the domains declared in the row's `Contract domains`.
- A scoped optimization review of current-run changes.
- A final completeness review against the original request.

## Scope Matrix

The matrix is derived from the profile, not fixed by this file:

| Scope source | Required verification |
|---|---|
| every `scopes[]` entry | `verify.focused` for touched behavior, plus `verify.build` when declared |
| scope touching a `contracts.domains` value | add the matching checklist from `contract-checklists.md` |
| row whose `Files` hit `sensitive_paths` | add `verify.broad` even for a small change |
| `workflow-only` | `validate_workflow.py`, CSV template validation, plan anchor validation, script smoke checks |

## Cost-Gated Checks

Expensive checks must not run by default. A profile marks them:

```yaml
scopes:
  - id: web
    verify:
      focused: "npm run test -- <target>"
      build: "npm run build"
      opt_in:
        coverage: "npm run test:coverage"
        e2e: "npm run e2e"
```

Anything under `verify.opt_in` runs only when the user explicitly asks for it,
or the approved plan selects it for a critical high-risk flow. `validate_profile.py`
rejects a profile that lists the same command as both an opt-in and a default
check. Do not lower a threshold to make an opt-in check pass.

## Complexity Scaling

- `simple`: focused check plus the narrow build for the touched scope.
- `medium`: focused checks, impacted builds, contract checks, and manual checks
  for changed UI behavior.
- `complex`: broad regression for touched scopes, migration verification when
  schema changed, static checks, and a documented completeness review.

## Manual Verification Rules

Use manual checks only when automation does not exist or cannot run locally.
Manual checks must include the exact URL or command, preconditions, steps,
expected result, and residual risk.

## Regression Rules

- Contract changes verify both the producer shape and the consumer behavior.
- Auth, payment, entitlement, and migration changes require broader regression
  than isolated UI or content work.
- Visual changes inspect the relevant breakpoints when a browser is available.
- Opt-in checks stay opt-in unless the user asks or the plan selects them.
- Do not mark `Regression_Status = DONE` until the declared broad checks pass
  or the skipped checks are justified with concrete blockers.
- Do not finish a run while requested behavior is incomplete without reporting
  it as blocked with a concrete reason.

## Runtime Reload

Some projects need a rebuild or service restart before verification is
meaningful. When `runtime.rebuild_command` is set in the profile, run it after
changing any input listed in `runtime.reload_notes` (dependency manifests,
container definitions, environment files, background worker registration, or
anything loaded only at process start). Hot reload of ordinary source files is
not a substitute.
