# Model Adaptation

This workflow runs on several host agents and model tiers. Match effort to the
stage instead of running everything at maximum reasoning.

## Capability Tiers

| Tier | Use for | Characteristics |
|---|---|---|
| `frontier` | Requirement alignment, ideation gate, persona review, delegation planning, final completeness review | Strongest reasoning, highest cost per call |
| `balanced` | Row implementation, focused test authoring, self-review | Good reasoning at moderate cost; the default |
| `fast` | Status writes, evidence recording, audit, report rendering, CSV enrichment | Mechanical transforms where reasoning adds nothing |

Tiers are roles, not product names. Model identifiers change; the mapping does
not. A project pins concrete models in its profile so an upgrade is a one-line
change:

```yaml
models:
  frontier: <strongest available model>
  balanced: <mid-tier model>
  fast: <smallest capable model>
```

Leave `models:` unset to inherit whatever the host session runs. That is the
correct default for most projects.

## Host Agent Knobs

### Claude Code

Skill frontmatter accepts `model` and `effort`:

```yaml
model: inherit
effort: high
```

`effort` accepts `low`, `medium`, `high`, `xhigh`, and `max`. It overrides the
session effort while the skill is active and clears on the next user message.
Raise it for the stages listed under `frontier` and leave it inherited
elsewhere.

Delegated rows use the host's subagent tool. Effort per worker is set on the
spawn call, not in this file.

### Codex and other GPT-based hosts

`dist/codex/agents/openai.yaml` keeps `policy.allow_implicit_invocation: false`
so the workflow only runs when named. Reasoning effort is a session or request
setting; apply the same stage-to-tier mapping.

### Hosts without an effort control

Run everything at the single available tier and record that in the plan when it
affects gate quality. Do not silently downgrade a gate.

## Stage To Tier Mapping

| Stage | Tier | Why |
|---|---|---|
| Requirement alignment and completeness scoring | `frontier` | A missed requirement costs the most downstream |
| Alternatives comparison | `frontier` | The decision constrains everything after it |
| Persona plan review | `frontier` | Adversarial review is the entire point |
| Delegation planning | `frontier` | Unsafe parallel groups corrupt shared contracts |
| Row implementation | `balanced` | Bounded scope with explicit acceptance |
| Focused test authoring | `balanced` | Bounded, and verified by running it |
| Self-review per row | `balanced` | Narrow diff |
| Final completeness review | `frontier` | Last gate before reporting done |
| Status writes and evidence recording | `fast` | Deterministic; validators enforce correctness |
| Audit, report, doctor | `fast` | Rendering already-recorded state |

## Context Budget

A loaded skill stays in context for the rest of the session, so every line in
`SKILL.md` is a recurring cost. Keep the entrypoint short and load references
only when the task needs them.

Prefer `build_worker_prompt.py` in its default compact persona mode.
`--full-persona` roughly doubles the prompt and dilutes the row boundary; use
it only for independent plan or code review.

## Anti-Patterns

- Raising effort to compensate for an underspecified plan. Fix the plan.
- Running mechanical status updates at the `frontier` tier.
- Pinning model identifiers in the skill instead of the project profile.
- Treating a stronger model as a substitute for reading the code or running the
  tests. Evidence gates apply identically at every tier.
