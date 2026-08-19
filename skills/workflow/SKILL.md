---
name: vibestack-workflow
description: >-
  Plan then issue CSV then verified execution, for substantial, high-risk, or
  multi-surface changes. Adapts to the host project through .vibestack/profile.yml.
  Explicit invocation only.
disable-model-invocation: true
argument-hint: "[fast|standard|prd-strict] <task description>"
license: MIT
compatibility: "Requires Python 3.10 or newer. Optional: git, rg."
metadata:
  version: "1.0.0"
  upstream: "https://github.com/VibeStack-AI/vibestack-workflow"
---

# VibeStack Workflow

Turn a request into an approved plan, an executable issue CSV, and verified
implementation with recorded evidence.

## Invocation

This skill runs only when invoked by name. Do not use it for routine work. Use
it when the task is complex, high-risk, multi-scope, migration-related,
PRD-heavy, or explicitly asks for plan-then-execute or broad verification.

Modes, lightest first:

- `fast`: small bounded change. Short plan, one or two rows, focused checks.
- `standard`: default. Source traceability, persona review, scoped regression.
- `prd-strict`: never auto-selected. Full source inventory, broad regression.

Record the activation reason and the mode selection reason in the plan.

## Project Profile

Every project fact resolves from `.vibestack/profile.yml`: scopes, verification
commands, sensitive paths, contract domains, artifact language, and the Python
interpreter. Run `/vibestack-adopt` when it is missing.

Without a profile the bundled generic profile applies, and every value it
cannot supply must be recorded as an assumption in the plan rather than guessed
silently.

Read `.vibestack/project-map.md` and `.vibestack/test-map.md` before planning.

## Start A Run

```bash
python <skill>/scripts/bootstrap_workflow.py \
  --task "<title>" --scope <profile scope id> --complexity <simple|medium|complex>
```

Fill the generated plan, then run `validate_plan.py` and `plan_quality_lint.py`.

Plans live in `plan/`, issue CSVs in `issues/`, and status events in
`issues/<stem>.events.jsonl`. All three are local state and must stay
untracked.

## Complete-First Default

Complete the requested behavior across every impacted scope. Keeping work
scoped means avoiding unrelated refactors and speculative abstractions, not
shipping only the happy path.

A run is complete when the requested workflow is usable, every impacted scope
is updated or explicitly ruled out with a reason, reachable states are handled,
and recorded evidence exists for the changed behavior.

## Quality Gates

- Research: score requirement completeness out of 10. Below 7, ask only for
  decisions that materially change the outcome.
- Ideation: for medium and complex work, compare at least two approaches and
  record why the selected one wins.
- Product judgment: fill the fields in `references/product-design-judgment.md`
  for product-facing `standard` and `prd-strict` runs.
- Persona review: score with the fixed rubric. Scores are recorded evidence,
  not the gate. The gate is objective: every validator passes and every
  blocking gap is resolved to none before `Issue CSV gate: passed`.
- Optimization: after implementation and focused checks, review only
  current-run changes for KISS, DRY, YAGNI, SOLID, and contract drift.
- Review: before responding, check the result against the request, plan, CSV,
  recorded evidence, skipped checks, and residual risk.

## Execution

Execute the approved CSV continuously. For each row: pick the first `TODO`
whose dependencies are complete, run `workflow_preflight.py` before the first
code change, set `Dev_Status = DOING`, implement fully inside the declared
scope, run the row's `Test_Method` through `record_test_evidence.py`, then mark
`DONE`. Self-review and set `Review1_Status`. After all rows, run the
optimization gate, then broad regression, then set `Regression_Status`.

Update statuses only through `update_issues_csv.py`; it validates transitions,
enforces batch safety, requires evidence for `DONE`, and appends to the event
log.

Pause only for high-risk operations, credentials, production risk, destructive
data actions, impossible tests, or product ambiguity that changes the outcome.
Do not commit unless the user explicitly asks.

Before the final response, run `workflow_status.py --require-complete`.

## Delegation

Delegate only explicit, dependency-complete, disjoint, independently verifiable
rows. The main session owns product decisions, high-risk work, final
integration, status writes, and reporting. Worker output is evidence, not
authority.

Run `plan_delegation.py` before parallelizing and `build_worker_prompt.py` for
each delegated row. Validate returned work with `validate_worker_scope.py`.

## References

Load only what the task needs:

`testing-policy.md`, `issue-csv-spec.md`, `workflow-command-guide.md`,
`persona-packs.md`, `contract-checklists.md`, `product-design-judgment.md`,
`delegation-and-closure.md`, `visual-runtime-verification.md`,
`model-adaptation.md`, `plan-quality-example.md`,
`project-map-template.md`, `test-map-template.md`.

## Scripts

Run any script with `--help`. Full catalog and usage live in
`references/workflow-command-guide.md`.
