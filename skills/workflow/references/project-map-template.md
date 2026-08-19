# Project Map Template

`/vibestack-adopt` fills this template and writes the result to
`.vibestack/project-map.md`. The workflow reads that generated file, never this
template.

Every path recorded here must exist. An entry pointing at a missing file is
worse than no entry: it sends implementation to the wrong place.

## Scopes

For each scope in `.vibestack/profile.yml`, record what it owns and where its
boundary is.

```markdown
### `<scope-id>`

- Owns:
- Entrypoint:
- Route, handler, or command registry:
- Business logic layer:
- Data models or schemas:
- Configuration:
- Tests:
```

## Contracts To Preserve

Record the contracts that must not drift, one line each, with the file that
defines them.

```markdown
- Public API surface: <where it is defined>
- Response shape: <envelope, raw, or framework default; where it is applied>
- Auth and permission model: <dependency or middleware and where it runs>
- Background jobs: <registration point and naming rules>
- Persistence: <migration tool and where revisions live>
- Client base URL or transport defaults: <where configured>
```

## Cross-Scope Dependencies

Record which scopes consume which contracts, so a change in one scope names its
consumers without rediscovery.

```markdown
- <scope-a> produces <contract>; consumed by <scope-b>, <scope-c>
```

## Shared Or Sensitive Areas

Paths that must stay in the main session. Keep this aligned with
`sensitive_paths` in the profile.

```markdown
- <path>: <why it is sensitive>
```

## Local Runtime

```markdown
- Rebuild command:
- Inputs that require a rebuild rather than hot reload:
- Processes that do not pick up source changes:
- Temporary artifact directory:
```

## Existing Non-Standard Content

Record anything an agent would otherwise treat as a mistake: legacy modules,
generated code, vendored dependencies, fixtures in another language, or
directories excluded from the normal rules.
