# Test Map Template

`/vibestack-adopt` fills this template and writes the result to
`.vibestack/test-map.md`. The workflow reads that generated file.

Purpose: turn "run the tests" into "run this test for this behavior". Without a
map, agents default to the broadest suite or skip verification entirely.

## Focused Targets

One row per behavior area. The target must be a real path or a runnable
selector, not a directory guess.

```markdown
| Area | Target |
|---|---|
| <behavior area> | `<test file or selector>` |
```

Record areas that have no test as well. An explicit gap is actionable; a
missing row is invisible.

```markdown
| <behavior area> | none - use `<manual check>` |
```

## Broad Suites

```markdown
| Scope | Command | Runtime |
|---|---|---|
| <scope-id> | `<command>` | <approximate duration> |
```

Runtime matters: the workflow prefers the narrowest reliable check, and an
agent cannot make that trade-off without knowing the cost.

## Opt-In Suites

Checks that are correct but expensive. These match `verify.opt_in` in the
profile and run only on explicit request or plan selection.

```markdown
| Check | Command | Why it is opt-in |
|---|---|---|
```

## Fixtures And Preconditions

```markdown
- Database or service required by <suite>:
- Environment variables required:
- Seed or fixture command:
- Known flaky targets and the reason:
```

## Scopes Without A Harness

List scopes that have no automated tests at all and the repeatable manual check
that substitutes. `validate_profile.py` warns about these; this section records
the agreed replacement.
