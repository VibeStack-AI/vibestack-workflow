# Plan: <short title>

## Goal

- Pass/fail outcome:

## Scope Classification

- Type: `<profile scope id>`
- Impacted surfaces:
- User/admin/system impact:

## Workflow Mode

- Mode: `fast` | `standard` | `prd-strict`
- Template tier: `prd-strict`
- Activation reason:
- Mode selection reason:

## Requirement Alignment

- Requirement completeness score:
  - Goal clarity: /3
  - Success criteria: /3
  - Scope boundaries: /2
  - Constraints: /2
  - Total: /10
- Primary user request:
- Observable success criteria:
- Complete user/admin/system path:
- In scope:
- Out of scope:
- Product or technical assumptions:

## Product Design Judgment

- User problem:
- Target user/admin/operator context:
- Primary journey:
- Product value:
- Simplicity boundary:
- UX states and recovery paths:
- Design tradeoffs:
- Non-goals:
- Success evidence:

## Persona Requirement Analysis

- Personas used:
- Primary persona findings:
- Advisory persona findings:
- Hidden constraints or PRD risks:
- Missing decisions resolved before planning:
- Verification evidence required by persona:

## Persona Plan Review

- Review iteration:
- Rubric scores: fill every dimension for `standard` and `prd-strict`; scores are recorded review evidence, and the execution gate is the objective validator suite plus blocking gaps resolved to none.
  - Requirement coverage: /10 - evidence:
  - Implementation clarity: /10 - evidence:
  - Contract safety: /10 - evidence:
  - Testability: /10 - evidence:
  - Delegation safety: /10 - evidence:
  - Rollback recovery: /10 - evidence:
  - Risk handling: /10 - evidence:
- Final persona scores:
  - Primary persona: /10 - rationale: ; blocking gaps:
  - Advisory persona 1: /10 - rationale: ; blocking gaps:
  - Advisory persona 2: /10 - rationale: ; blocking gaps:
- Average score:
- Rubric gate failures:
- Required revisions:
- Revisions applied:
- Final average score:
- Issue CSV gate:

## Source Requirement Traceability

- Source inventory needed: yes | no
- `R1`:
- `R2`:
- `R3`:
- Requirement coverage:
- Dropped or merged source details:

## Figma Design Contract

- Figma inventory needed: yes | no
- `F1` source node:
- `F1` target surface:
- `F1` required assets:
- `F1` reference screenshot:
- `F1` desktop browser check:
- `F1` mobile browser check:
- Accepted visual differences:
- Figma tool blockers:

## Alternatives Considered

- Option 1:
- Option 2:
- Recommended option:
- Reason alternatives were rejected or deferred:

## Selected Approach

- Approach:
- Rationale:
- Contract impact:
- Verification impact:

## Current-State Facts

- Entrypoints inspected:
- Routes/services/components inspected:
- Existing tests inspected:
- Contracts to preserve:

## Decisions and Assumptions

- Confirmed decisions:
- Assumptions:
- Open questions resolved before execution:

## Prompt Conflict Resolution

- Conflicting or ambiguous instructions:
- Selected interpretation:
- Reason:
- Requirements affected:

## Persona Pack Strategy

- Primary persona pack:
- Advisory persona packs:
- Pack selection rationale:
- Persona context to embed in delegated prompts:
- Persona conflicts and precedence:

## Subagent Delegation Strategy

- Delegation available:
- Parallel eligibility:
- Rows or checks to delegate:
- Rows or checks kept in main session:
- Worker prompt context:
- Worker forbidden actions:
- Worker evidence required:
- Fallback when delegation is unavailable:
- Main-session integration and verification owner:

## Implementation Phases

1. Phase 1 - research the request, score requirement completeness, and resolve only material missing information.
2. Phase 2 - compare feasible approaches when required by complexity, then select the approach that preserves project contracts.
3. Phase 3 - implement every impacted scope required by the request.
4. Phase 4 - add or update focused tests for changed behavior and relevant states.
5. Phase 5 - run focused checks, perform the scoped optimization review, then run broad regression and browser/manual checks for all impacted surfaces.
6. Phase 6 - perform a final completeness review and update workflow rules if the task exposed reusable gaps.

## Completeness Gate

- Happy path:
- Loading state:
- Empty state:
- Error state:
- Unauthorized or forbidden state:
- Permission or role behavior:
- Cross-surface integration:
- Mobile/desktop layout or manual browser check:
- Data, migration, background job, email, storage, payment, or content side effects:
- Final user-visible finish:

## Issue CSV

- Path: `issues/<YYYY-MM-DD_HH-mm-ss>-<slug>.csv`
- The plan and CSV must share the same timestamp and slug.
- `plan/` and `issues/` are ignored by Git and are local workflow state.
- Column spec: `references/issue-csv-spec.md`

## Test Matrix

- Broad checks per scope:
- Focused checks per scope:
- Interface checks:
- End-to-end checks:
- Operational surface checks:
- Migration and data checks:
- Static/content:
- Manual:

## Verification Evidence

- Focused checks:
- Broad checks:
- Browser or manual checks:
- Design fidelity checks:
- Skipped checks and concrete blockers:
- Residual risk:

## Design Fidelity Acceptance

- Figma sources checked:
- Reference screenshots captured:
- Browser screenshots or checks completed:
- Asset provenance verified:
- Desktop differences:
- Mobile differences:
- Accepted mismatches and reasons:

## Optimization Review

- KISS findings:
- DRY findings:
- YAGNI findings:
- SOLID findings:
- Cross-scope contract drift findings:
- Scoped improvements applied:
- Deferred or rejected optimizations:

## Contract Checklists

- API contract:
- Shared services:
- Backward compatibility:
- Auth and permissions:
- Migration:
- Entitlements:
- Touchpoints:
- Background jobs:
- Storage and uploads:
- Content and seeds:
- Consumers:

## Acceptance Checklist

- [ ] Requested behavior is implemented across every impacted surface.
- [ ] Complete-first acceptance is satisfied without hidden happy-path-only gaps.
- [ ] Existing API paths, response envelopes, auth behavior, and legacy compatibility are preserved unless intentionally changed.
- [ ] Relevant focused and broad regression checks pass.
- [ ] Workflow artifacts match the declared artifact language.
- [ ] `plan/` and `issues/` remain local-only workflow state.
- [ ] Temporary artifacts are removed or kept only under the profile artifacts directory with a stated reason.

## Risks / Blockers

- Product ambiguity:
- API compatibility:
- Schema/data:
- UI regression:
- Environment/credential:

## References

- `.vibestack/project-map.md`
- `.vibestack/test-map.md`
- `references/testing-policy.md`
- `references/product-design-judgment.md`

## Rollback / Recovery

- Code rollback:
- Data/schema recovery:
- Config or feature fallback:

## Continuous Rule Improvement

- Does this task expose a reusable gap in the host rules or this workflow?
- If yes, describe the rule update:

## Continuation Notes

- Plan path:
- Issue CSV path:
- Completed issue rows:
- Next eligible issue row:
- Commands run:
- Blocked checks:
- Residual risk:
- Resume instructions:

## Final Response Shape

- Changed files:
- Behavior changed:
- Tests run:
- Skipped checks and reasons:
- Optimization review outcome:
- Temporary artifacts:
- Workflow or rule updates:
