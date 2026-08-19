# Issue CSV Specification

Issue CSV files are local execution contracts for approved the project plans. They are generated under `issues/`, which is ignored by Git.

## Required Columns

All columns are required and must be populated:

| Column | Description |
|---|---|
| `ID` | Unique issue ID, such as `A1`, `A2`, or `B1` |
| `Title` | Short action-oriented title |
| `Description` | Scope and boundary of the row |
| `Acceptance` | Concrete pass/fail done criteria |
| `Test_Method` | Verification method: command, tool, or manual steps |
| `Tools` | MCP/tool in `server:tool` format, or `manual` / `none` |
| `Dev_Status` | `TODO`, `DOING`, or `DONE` |
| `Review1_Status` | `TODO`, `DOING`, or `DONE` |
| `Regression_Status` | `TODO`, `DOING`, or `DONE` |
| `Files` | Concrete paths, modules, or bounded globs |
| `Dependencies` | Other issue IDs joined with `|`, or `none` |
| `Notes` | Structured row metadata using the canonical field grammar below |

## Notes Field Grammar

`Notes` holds `;`-separated `key: value` segments. Keys come from the canonical field order; segments whose key is not in this list are preserved as trailing prose. Values must not contain `;`.

Canonical field order: `Requirements`, `Figma`, `Role owner`, `Review personas`, `Persona packs`, `Contract domains`, `Delegation`, `Acceptance evidence`, `Worker evidence`, `Score source`, `Free notes`.

- Required core fields for execution-ready rows: `Requirements: R1|R2`, `Figma: F1|none`, `Delegation: main-session or worker:bounded-purpose`, `Acceptance evidence: ...`, `Worker evidence: none or required when delegated`.
- `Contract domains` declares the shared contracts the row touches: one or more of `api`, `auth`, `data-model`, `shared-service`, joined with `|`, or `none`. `plan_delegation.py` uses it as the authoritative parallel-conflict signal; rows without it fall back to a heuristic that is reported as a warning.
- `Role owner`, `Review personas`, `Persona packs`, and `Score source` are optional enrichment fields used by prompts, templates, and reports.
- `Free notes` holds appended prose. `update_issues_csv.py --note` writes here and rejects note text containing `;` or starting with a structured key.
- Use `enrich_issues_csv.py` to fill missing fields before validation when a CSV was drafted manually.

## Event Log

Every status change written through `update_issues_csv.py` appends one JSON line to `issues/<stem>.events.jsonl` with `ts`, `row`, `field`, `from`, `to`, `actor`, `note`, `reason`, `forced`, `manual_evidence`, and `skipped_evidence`. `workflow_status.py`, `workflow_doctor.py`, and `workflow_report.py` read this log for last-transition timestamps, resume context, and evidence waivers. The event log is local-only state like the CSV itself.

## Row Quality Rules

- A row should be completable in one focused implementation pass.
- A row must not require another product decision.
- `Acceptance` must be observable, pass/fail, and tied to complete user-visible behavior for the row.
- `Test_Method` must be runnable or manually repeatable.
- `Files` must name the likely ownership boundary.
- Dependencies must make execution order obvious.
- For plans that contain a source requirement inventory, each row must map to source IDs in `Notes` using `Requirements: R1|R2; Figma: F1|none`.
- Execution-ready rows must also record `Delegation:`, `Acceptance evidence:`, and `Worker evidence:` in `Notes` so worker boundaries and validation evidence are reviewable. Add `Role owner:`, `Review personas:`, `Persona packs:`, and `Score source:` only when they provide useful prompt or review context.
- Before execution, run `validate_requirement_coverage.py --plan <plan> --issues <csv>` to verify every active plan `R#` and `F#` is covered by at least one row and every row reference points back to a real plan source ID.
- Before execution, run `validate_issue_readiness.py <csv>` to catch generic acceptance text, non-repeatable manual checks, overly broad implementation file scopes, dependency cycles, and regression rows that do not depend on implementation rows.
- Before delegating a row, run `build_worker_prompt.py <csv> --id <row-id>` and use the generated bounded prompt as the worker handoff contract. The prompt uses compact persona text by default; add `--full-persona` only when the worker needs the complete persona planning and review lens.
- Before closure, run `validate_worker_evidence.py <csv>`. Completed rows with `Delegation: worker:*` must replace placeholder worker evidence with concrete `Worker evidence` details using `worker name=...|files inspected=...|commands run=...|results=...|residual risk=...`.
- Keep the CSV header stable. Do not add columns for role, delegation, or evidence unless a future workflow migration explicitly changes every script and template together.
- Figma-backed UI rows must name the source node, target surface, asset provenance, screenshot reference, and desktop/mobile browser verification in the row fields.
- Keep all text English.
- Do not include secrets, tokens, private credentials, or production data.
- Do not leave placeholders such as `<target>`, `<slug>`, `TODO`, or `TBD` in execution-ready rows unless the field explicitly allows `TBD` as a sentinel.
- Dependencies must reference existing issue IDs, joined with `|`, or use `none`.
- `Files` should reference existing paths/globs or one of the allowed sentinels.

## Complete-First Row Rules

- Implementation rows must include every surface required by the approved plan, not only the first file that makes a test pass.
- UI rows must account for loading, empty, success, error, and unauthorized or forbidden states when those states can occur.
- API rows must account for success, failure, auth/permission, response shape, and consumer compatibility when relevant.
- Regression rows must require exact command output or repeatable manual evidence, plus explicit blockers for skipped checks.
- A row is not `DONE` if the requested behavior is only structurally present but not usable in the intended workflow.
- A row is not `DONE` if any referenced `R#` or `F#` source item remains unverified without a blocker recorded in `Notes`.

## Row Types

Derive row types from the scopes declared in `.vibestack/profile.yml`. A row
should map to exactly one scope so its `Files`, `Test_Method`, and persona
packs stay coherent. Typical shapes:

- One implementation row per scope the request touches.
- One contract row when a shared domain in `contracts.domains` changes, owned
  by the producing scope and listing every consumer in `Files`.
- One migration row when schema changes, paired with the model and consumer
  follow-up.
- One regression and completeness row that depends on all implementation rows.
- One workflow-rule row when the task exposes reusable process ambiguity.

## Status Rules

- `Dev_Status`: implementation progress.
- `Review1_Status`: self-review after the issue is implemented and checked.
- `Regression_Status`: final regression after the full issue batch is complete.

Allowed values are exactly `TODO`, `DOING`, and `DONE`.

Update status fields with `scripts/update_issues_csv.py` so every change is revalidated, transition-checked, and event-logged before it is written.

Transition rules enforced by the helper:

- `Dev_Status` moves forward only: `TODO -> DOING -> DONE`. Skipping `DOING` or moving backward requires `--force --reason`.
- `Review1_Status` and `Regression_Status` may move `TODO -> DOING -> DONE` or `TODO -> DONE`, but only after their prerequisite field (`Dev_Status`, then `Review1_Status`) is `DONE`.
- `--done-row` applies the three fields in order and obeys the same rules; it is for finishing a row that was actually started.
- Setting `Dev_Status = DONE` requires at least one passing recorded evidence entry for the row (see `record_test_evidence.py`), or an explicit `--manual-evidence "<repeatable steps + result>"`, or `--skip-evidence --reason "<concrete blocker>"`. Waivers are written to the event log.

Run status update commands one at a time for the same CSV; the update helper serializes writes with a lock. Multiple rows may have `Dev_Status = DOING` when they are part of an approved parallel group. `update_issues_csv.py --start-parallel "A1|A2"` validates the batch with the delegation planner first and refuses unsafe groups unless `--force-parallel --reason` is given.

Only mark `DONE` after the declared test/manual check passes. If a check cannot run, record the blocker through `--skip-evidence --reason` so the waiver is auditable.

## Sentinel Values

Use these when a required field is not applicable:

| Field | Allowed sentinels |
|---|---|
| `Files` | `N/A`, `external`, `TBD`, `module:<name>`, or a path/glob |
| `Dependencies` | `none` |
| `Notes` | No sentinel is allowed for execution-ready rows; include `Requirements: R1; Figma: none; Role owner: validation-reviewer; Review personas: validation-reviewer; Persona packs: validation-reviewer; Contract domains: none; Delegation: main-session; Acceptance evidence: row Test_Method; Worker evidence: none; Score source: plan Persona Plan Review iteration 1` when there is no extra context |
| `Tools` | `manual` or `none` |

## CSV Formatting

- If a field contains commas, wrap the field in double quotes.
- Escape literal double quotes by doubling them.
- Use `|` inside a field to list multiple files, commands, notes, or dependencies.
- Keep one issue row per line.
