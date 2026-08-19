---
mode: plan
task: example filled workflow plan
created_at: "2000-01-01T00:00:00+00:00"
complexity: medium
workflow_schema: "2"
---

# Example Filled Workflow Plan

Use this example as a quality baseline for filled plans. Keep actual plans specific to the user's request and current repository facts.

## Goal

- Pass/fail outcome: Add a focused workflow-only rule update and prove the workflow validation suite still passes.

## Scope Classification

- Type: `workflow-only`
- Impacted surfaces: `the skill directory`, `AGENTS.md`
- User/admin/system impact: Future agents receive stronger workflow guidance without changing product runtime behavior.

## Workflow Mode

- Mode: `standard`
- Activation reason: The user explicitly requested a workflow rule update.
- Mode selection reason: The task is workflow-only and needs validators, but it is not PRD-heavy enough for `prd-strict`.

## Requirement Alignment

- Requirement completeness score:
  - Goal clarity: 3/3
  - Success criteria: 3/3
  - Scope boundaries: 2/2
  - Constraints: 2/2
  - Total: 10/10
- Primary user request: Improve the repository workflow rules without changing application code.
- Observable success criteria: Workflow files document the rule, validation passes, and no generated artifacts remain.
- Complete user/admin/system path: Agents can read the canonical workflow and follow the updated rule during future runs.
- In scope: Workflow skill text, plan template, validation scripts, and workflow references.
- Out of scope: Application runtime behavior, database migrations, Git commits, production deployment, and external tool installation.
- Product or technical assumptions: The existing `plan/` and `issues/` local state model remains canonical.

## Product Design Judgment

- User problem: Future agents need clear workflow guidance without carrying excessive entrypoint context.
- Target user/admin/operator context: Codex agents executing workflow-only repository maintenance in local development.
- Primary journey: Read the canonical skill, choose the right workflow mode, update scoped workflow files, run validation, and report exact evidence.
- Product value: The workflow remains easier to follow while preserving quality gates and local execution safety.
- Simplicity boundary: Keep the change in existing skill, reference, template, and validator surfaces without changing application runtime behavior.
- UX states and recovery paths: Validation failure explains missing anchors or invalid workflow artifacts; generated-file cleanup remains explicit.
- Design tradeoffs: Prefer concise skill entrypoints and direct references over duplicating detailed process text in multiple files.
- Non-goals: Do not redesign application UX, add new issue CSV columns, add new hooks, or change runtime product behavior.
- Success evidence: `validate_workflow.py`, skill quick validation, CSV template validation, generated-file cleanup, and final diff review pass.

## Persona Requirement Analysis

- Personas used: `workflow-maintainer`, `validation-reviewer`, `system-integrator`.
- Primary persona findings: `workflow-maintainer` requires the rule to live in canonical skill guidance, direct references, templates, and validators rather than scattered prose.
- Advisory persona findings: `validation-reviewer` requires observable checks for every new gate; `system-integrator` requires no runtime application contract changes.
- Hidden constraints or PRD risks: Plans that only mention review prose can still pass unless validators enforce objective anchors and prd-strict score thresholds.
- Missing decisions resolved before planning: Keep the existing `plan/` and `issues/` layout and do not add hooks or CSV columns for this workflow-only change.
- Verification evidence required by persona: Plan validation, workflow validation, skill quick validation, CSV template validation, and generated-file cleanup.

## Persona Plan Review

- Review iteration: 1.
- Rubric scores: all dimensions meet the execution gate.
  - Requirement coverage: 8.8/10 - evidence: `R1` and `R2` are represented in plan scope and validation tasks.
  - Implementation clarity: 8.6/10 - evidence: The plan names workflow files, `assets/_template-standard.md`, validators, and verification commands.
  - Contract safety: 9.0/10 - evidence: Runtime API, schema, auth, and UI contracts are out of scope for `the skill directory` edits.
  - Testability: 8.7/10 - evidence: `validate_workflow.py`, skill quick validation, and CSV template validation are repeatable.
  - Delegation safety: 8.4/10 - evidence: Main-session ownership and bounded review worker usage are separated per `delegation-and-closure.md`.
  - Rollback recovery: 8.5/10 - evidence: Rollback is limited to workflow-only file edits under `the skill directory`.
  - Risk handling: 8.6/10 - evidence: English-only artifacts, generated-file cleanup, and residual risk are recorded via `workflow_check.py`.
- Final persona scores:
  - workflow-maintainer: 8.8/10 - rationale: The plan updates canonical skill guidance, templates, references, and validators without adding unnecessary directories; blocking gaps: none.
  - validation-reviewer: 8.6/10 - rationale: The plan defines repeatable checks and treats persona scores as review evidence behind the objective validator gates; blocking gaps: none.
  - system-integrator: 8.7/10 - rationale: The plan preserves runtime contracts and limits the change to workflow-only surfaces; blocking gaps: none.
- Average score: 8.7/10.
- Rubric gate failures: none.
- Required revisions: None after iteration 1.
- Revisions applied: The plan keeps CSV schema stable and places evidence in `Notes`.
- Final average score: 8.7/10.
- Issue CSV gate: passed

## Source Requirement Traceability

- Source inventory needed: yes.
- `R1`: Improve repository workflow rules without changing runtime behavior.
- `R2`: Prove workflow validation still passes.
- Requirement coverage: `R1` is covered by workflow file edits; `R2` is covered by validation commands.
- Dropped or merged source details: None.

## Figma Design Contract

- Figma inventory needed: no.
- `F1` source node: N/A.
- `F1` target surface: N/A.
- `F1` required assets: N/A.
- `F1` reference screenshot: N/A.
- `F1` desktop browser check: N/A.
- `F1` mobile browser check: N/A.
- Accepted visual differences: N/A.
- Figma tool blockers: N/A.

## Alternatives Considered

- Option 1: Add the rule only to `AGENTS.md`.
- Option 2: Add the rule to the canonical Codex workflow skill and keep AGENTS guidance aligned.
- Recommended option: Option 2.
- Reason alternatives were rejected or deferred: `AGENTS.md` alone would not update plan templates or script validation.

## Selected Approach

- Approach: Update the canonical Codex workflow skill, keep AGENTS guidance aligned, and validate with the workflow script.
- Rationale: This keeps one source of truth for Codex workflow execution while preserving repository-level project guidance.
- Contract impact: No public API, schema, auth, or frontend contract changes.
- Verification impact: Workflow-only validation, CSV template validation, English-only check, and generated-file cleanup.

## Current-State Facts

- Entrypoints inspected: `AGENTS.md`, `the skill directory/SKILL.md`
- Routes/services/components inspected: Not applicable for workflow-only scope.
- Existing tests inspected: `validate_workflow.py`, `validate_issues_csv.py`
- Contracts to preserve: English-only workflow artifacts, local-only `plan/` and `issues/`, existing CSV schema, and existing script CLI arguments.

## Decisions and Assumptions

- Confirmed decisions: Keep the current workflow structure.
- Assumptions: No application runtime behavior should change.
- Open questions resolved before execution: No product ambiguity remains.

## Prompt Conflict Resolution

- Conflicting or ambiguous instructions: None.
- Selected interpretation: Treat this as workflow-only.
- Reason: The request targets agent behavior, templates, and validation.
- Requirements affected: `R1`, `R2`.

## Persona Pack Strategy

- Primary persona pack: `workflow-maintainer`.
- Advisory persona packs: `validation-reviewer`.
- Pack selection rationale: The task changes workflow guidance and validation artifacts only.
- Persona context to embed in delegated prompts: Workflow rules, validation expectations, and changed file boundaries if a review worker is used.
- Persona conflicts and precedence: `AGENTS.md`, user requirements, and validation scripts override persona guidance.

## Subagent Delegation Strategy

- Delegation available: Optional.
- Parallel eligibility: Only bounded review or validation-log analysis can be parallelized because workflow scripts and templates share contracts.
- Rows or checks to delegate: Bounded changed-file review or validation log analysis.
- Rows or checks kept in main session: Workflow edits, status updates, final integration, and final response.
- Worker prompt context: Exact changed files, acceptance criteria, forbidden actions, and expected review output.
- Worker forbidden actions: No git operations, destructive filesystem actions, production calls, or user clarification.
- Worker evidence required: Worker name, issue row, persona packs used, files inspected, files changed, commands run, results, blockers or deviations, residual risk, and recommended main-session verification.
- Fallback when delegation is unavailable: Complete the workflow-only review in the main session.
- Main-session integration and verification owner: The main session verifies all changes before marking statuses done.

## Implementation Phases

1. Phase 1 - update canonical workflow rules.
2. Phase 2 - update templates and references.
3. Phase 3 - update validation coverage.
4. Phase 4 - run workflow-only checks.

## Completeness Gate

- Happy path: Future workflow runs can follow the new rule.
- Loading state: N/A for workflow-only scope.
- Empty state: N/A for workflow-only scope.
- Error state: Validation reports missing anchors or invalid CSV content.
- Unauthorized or forbidden state: N/A for workflow-only scope.
- Permission or role behavior: N/A for workflow-only scope.
- Cross-surface integration: Codex workflow and repository agent guidance remain aligned.
- Mobile/desktop layout or manual browser check: N/A for workflow-only scope.
- Data, migration, background job, email, storage, payment, or content side effects: N/A for workflow-only scope.
- Final user-visible finish: Final response reports changed workflow files and exact checks.

## Issue CSV

- Path: `issues/2000-01-01_00-00-00-example-filled-workflow-plan.csv`
- The plan and CSV must share the same timestamp and slug.
- `plan/` and `issues/` are ignored by Git and are local workflow state.
- Column spec: `references/issue-csv-spec.md`

## Test Matrix

- Backend: N/A for workflow-only scope.
- Focused backend: N/A for workflow-only scope.
- User frontend: N/A for workflow-only scope.
- User E2E: N/A for workflow-only scope.
- Operational surface: N/A for workflow-only scope.
- Migration/data: N/A for workflow-only scope.
- Static/content: Run workflow validation and English-only checks.
- Manual: Inspect final diff for scope control.

## Verification Evidence

- Focused checks: `"scripts/validate_workflow.py"`
- Broad checks: `./scripts/validate-test-env.sh` when broader workflow environment validation is needed.
- Browser or manual checks: Manual diff review for workflow-only scope.
- Design fidelity checks: N/A.
- Skipped checks and concrete blockers: Application tests are skipped because no runtime code changed.
- Residual risk: Future agents may still write weak plans if they ignore validation output.

## Design Fidelity Acceptance

- Figma sources checked: N/A.
- Reference screenshots captured: N/A.
- Browser screenshots or checks completed: N/A.
- Asset provenance verified: N/A.
- Desktop differences: N/A.
- Mobile differences: N/A.
- Accepted mismatches and reasons: N/A.

## Optimization Review

- KISS findings: Keep the rule in canonical workflow files and avoid a new directory system.
- DRY findings: Reuse existing validation scripts and templates.
- YAGNI findings: Do not add app runtime tests for workflow-only text changes.
- SOLID findings: Keep validation logic in scripts and workflow guidance in Markdown references.
- Cross-scope contract drift findings: No runtime contracts changed.
- Scoped improvements applied: Validation covers workflow artifacts touched by the task.
- Deferred or rejected optimizations: Do not add broad app test harness changes for workflow-only scope.

## Contract Checklists

- Client API envelope: N/A.
- Shared services: N/A.
- Legacy path compatibility: N/A.
- Auth/admin permission: N/A.
- Migration: N/A.
- Access grant/entitlement: N/A.
- Email/touchpoint: N/A.
- Background jobs: N/A.
- Object storage/upload: N/A.
- Content seed/import: N/A.
- Frontend consumer: N/A.

## Acceptance Checklist

- [x] Requested behavior is implemented across every impacted surface.
- [x] Complete-first acceptance is satisfied without hidden happy-path-only gaps.
- [x] Existing API paths, response envelopes, auth behavior, and legacy compatibility are preserved unless intentionally changed.
- [x] Relevant focused and broad regression checks pass.
- [x] No Chinese text was introduced into repository files.
- [x] `plan/` and `issues/` remain local-only workflow state.
- [x] Temporary artifacts are removed or kept only under `tmp/dev-artifacts/` with a stated reason.

## Risks / Blockers

- Product ambiguity: None.
- API compatibility: No API changes.
- Schema/data: No schema or data changes.
- UI regression: No UI changes.
- Environment/credential: No credentials required.

## References

- `AGENTS.md`
- `references/project-map.md`
- `references/testing-policy.md`
- `references/product-design-judgment.md`

## Rollback / Recovery

- Code rollback: Revert the workflow-only file edits.
- Data/schema recovery: N/A.
- Config or feature fallback: N/A.

## Continuous Rule Improvement

- Does this task expose a reusable gap in `AGENTS.md` or `vibestack-workflow`? Yes.
- If yes, describe the rule update: Add automated checks for filled plan quality gates.

## Continuation Notes

- Plan path: `plan/2000-01-01_00-00-00-example-filled-workflow-plan.md`
- Issue CSV path: `issues/2000-01-01_00-00-00-example-filled-workflow-plan.csv`
- Completed issue rows: WF1, WF2
- Next eligible issue row: none
- Commands run: `validate_workflow.py`
- Blocked checks: none
- Residual risk: Future task-specific plans still need repository-specific facts.
- Resume instructions: Review the issue CSV and continue from the first row that is not `DONE`.

## Final Response Shape

- Changed files: Workflow files only.
- Behavior changed: Workflow quality gates are validated.
- Tests run: Workflow validation.
- Skipped checks and reasons: Application tests skipped because runtime code did not change.
- Optimization review outcome: Scoped workflow review complete.
- Temporary artifacts: none.
- Workflow or AGENTS updates: Workflow validation updated.
