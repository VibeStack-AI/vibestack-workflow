# Workflow Command Guide

Use these commands when creating, validating, executing, delegating, auditing, or closing workflow runs.

## Plan And Issue Creation

For new workflow runs, prefer the bootstrap helper when a scope template is enough:

```bash
"scripts/bootstrap_workflow.py" \
  --task "<title>" \
  --scope <profile scope id> \
  --complexity <simple|medium|complex>
```

Request strict PRD handling explicitly; bootstrap never selects `prd-strict` automatically:

```bash
"scripts/bootstrap_workflow.py" \
  --task "<title>" \
  --scope <profile scope id> \
  --workflow-mode prd-strict
```

Create a plan directly when a prepared body file or unusual recovery path is required:

```bash
"scripts/create_plan.py" \
  --task "<title>" --complexity <simple|medium|complex> --template
```

Select a specific template tier when creating a plan directly:

```bash
"scripts/create_plan.py" \
  --task "<title>" --complexity <simple|medium|complex> --template \
  --template-tier <fast|standard|prd-strict|full>
```

Create an issue CSV from prepared content:

```bash
"scripts/create_issues_csv.py" \
  --plan "plan/<timestamp>-<slug>.md" --body-file "<prepared-csv>"
```

Create an issue CSV from a bundled scope template:

```bash
"scripts/create_issues_csv.py" \
  --plan "plan/<timestamp>-<slug>.md" --scope <profile scope id>
```

## Validation

Validate a filled plan:

```bash
"scripts/validate_plan.py" \
  "plan/<timestamp>-<slug>.md"
```

Lint a filled plan for concrete non-theatrical evidence:

```bash
"scripts/plan_quality_lint.py" \
  "plan/<timestamp>-<slug>.md"
```

Validate an issue CSV:

```bash
"scripts/validate_issues_csv.py" \
  "issues/<timestamp>-<slug>.csv"
```

Lint issue rows for execution readiness:

```bash
"scripts/validate_issue_readiness.py" \
  "issues/<timestamp>-<slug>.csv"
```

Validate delegated worker evidence before closure:

```bash
"scripts/validate_worker_evidence.py" \
  "issues/<timestamp>-<slug>.csv"
```

Validate source coverage before execution:

```bash
"scripts/validate_requirement_coverage.py" \
  --plan "plan/<timestamp>-<slug>.md" --issues "issues/<timestamp>-<slug>.csv"
```

Run real-execution preflight before changing code:

```bash
"scripts/workflow_preflight.py" \
  --plan "plan/<timestamp>-<slug>.md" --issues "issues/<timestamp>-<slug>.csv"
```

Preflight treats workflow-local skill maintenance changes as warnings. Product/source dirty worktree changes fail by default; use `--allow-dirty` only when the active plan explicitly accepts that risk.

Validate an approved parallel batch before starting it:

```bash
"scripts/workflow_preflight.py" \
  --plan "plan/<timestamp>-<slug>.md" --issues "issues/<timestamp>-<slug>.csv" --batch "A1|A2"
```

Run aggregate workflow checks:

```bash
"scripts/workflow_check.py" \
  --plan "plan/<timestamp>-<slug>.md" --issues "issues/<timestamp>-<slug>.csv" --all-csv-templates --require-complete
```

Diagnose current workflow state and get the next recommended action:

```bash
"scripts/workflow_doctor.py" \
  --plan "plan/<timestamp>-<slug>.md" --issues "issues/<timestamp>-<slug>.csv"
```

## Issue Status

Update status fields through the helper instead of manual CSV edits. Every change is transition-validated and appended to `issues/<stem>.events.jsonl`:

```bash
"scripts/update_issues_csv.py" \
  "issues/<timestamp>-<slug>.csv" --id A1 --field Dev_Status --status DOING
```

Mark a row done. `Dev_Status = DONE` requires passing recorded evidence for the row, or an explicit waiver:

```bash
"scripts/update_issues_csv.py" \
  "issues/<timestamp>-<slug>.csv" --id A1 --field Dev_Status --status DONE
"scripts/update_issues_csv.py" \
  "issues/<timestamp>-<slug>.csv" --id A1 --field Dev_Status --status DONE \
  --manual-evidence "open /dashboard as admin and verify the new column renders"
"scripts/update_issues_csv.py" \
  "issues/<timestamp>-<slug>.csv" --id A1 --field Dev_Status --status DONE \
  --skip-evidence --reason "local Postgres unavailable; verified by focused unit test only"
```

Start an approved parallel group. The helper validates the batch with the delegation planner and refuses unsafe groups unless `--force-parallel --reason` is given:

```bash
"scripts/update_issues_csv.py" \
  "issues/<timestamp>-<slug>.csv" --start-parallel "A1|A2"
```

Use `--actor <name>` to attribute worker-driven updates in the event log, and `--force --reason "<text>"` for deliberate non-forward transitions.

Check final issue CSV completion:

```bash
"scripts/workflow_status.py" \
  --plan "plan/<timestamp>-<slug>.md" --issues "issues/<timestamp>-<slug>.csv" --require-complete
```

Build a final workflow report:

```bash
"scripts/workflow_report.py" \
  --plan "plan/<timestamp>-<slug>.md" --issues "issues/<timestamp>-<slug>.csv" --require-complete
```

Enforce evidence-strict closure (every Dev-DONE row must have passing recorded evidence or a logged waiver):

```bash
"scripts/workflow_report.py" \
  --plan "plan/<timestamp>-<slug>.md" --issues "issues/<timestamp>-<slug>.csv" --require-complete --require-evidence
```

Include recorded test evidence in the final report:

```bash
"scripts/workflow_report.py" \
  --plan "plan/<timestamp>-<slug>.md" --issues "issues/<timestamp>-<slug>.csv" \
  --evidence "tmp/dev-artifacts/workflow-evidence/<timestamp>-<slug>.jsonl" --require-complete
```

Run update commands one at a time for the same CSV file. The helper serializes writes with a lock, and a single command can mark multiple approved parallel rows as `DOING`.

## Delegation

Plan safe delegation groups:

```bash
"scripts/plan_delegation.py" \
  "issues/<timestamp>-<slug>.csv"
```

Validate a proposed parallel batch directly:

```bash
"scripts/plan_delegation.py" \
  "issues/<timestamp>-<slug>.csv" --batch "A1|A2"
```

Build a bounded worker prompt:

```bash
"scripts/build_worker_prompt.py" \
  "issues/<timestamp>-<slug>.csv" --id A1
```

`build_worker_prompt.py` uses compact persona mode by default. Add `--full-persona` only when the worker needs the complete persona planning and review lens.

Estimate prompt size without printing the full prompt:

```bash
"scripts/build_worker_prompt.py" \
  "issues/<timestamp>-<slug>.csv" --id A1 --summary
```

Validate worker changed files before accepting delegated work:

```bash
"scripts/validate_worker_scope.py" \
  "issues/<timestamp>-<slug>.csv" --id A1 --from-git
```

Record a real verification command as JSONL evidence:

```bash
"scripts/record_test_evidence.py" \
  --issues "issues/<timestamp>-<slug>.csv" --row A1 --label "focused-pytest" -- \
  -m pytest "backend/tests/test_vibestack_workflow_scripts.py" -q
```

## Audit

Use low-noise local audit output for normal checks:

```bash
"scripts/workflow_audit.py" \
  --current-only --quiet
```

Use full audit output only when diagnosing stale historical plans, orphaned issue CSVs, or lock files. Add `--ignore-stale` when old incomplete local files are expected and should not be treated as a current problem.

Diagnose and heal recoverable local state (stale locks, orphan issue CSVs):

```bash
"scripts/workflow_doctor.py" --heal
"scripts/workflow_doctor.py" --heal --execute
```

Preview old local workflow files before archiving:

```bash
"scripts/workflow_archive.py" \
  --older-than-days 30
```

Add `--execute` only after reviewing the dry-run output.

## Migration

Upgrade local v1 plan/issue files to the current workflow schema (adds `workflow_schema` frontmatter and `Contract domains` Notes defaults):

```bash
"scripts/migrate_workflow_files.py"
"scripts/migrate_workflow_files.py" --execute
```

## Script Catalog

Every CLI script in this skill. Run any of them with `--help`.

| Script | Purpose |
|---|---|
| `bootstrap_workflow.py` | Create a matching plan and issue CSV from the profile scope template |
| `build_worker_prompt.py` | Build a bounded worker prompt from one issue CSV row |
| `create_issues_csv.py` | Create an issue CSV from a rendered scope template or prepared content |
| `create_plan.py` | Create a plan with schema-stamped frontmatter |
| `detect_stack.py` | Detect the project stack and draft a workflow profile |
| `enrich_issues_csv.py` | Fill missing issue CSV Notes fields |
| `list_plans.py` | List local plan summaries |
| `migrate_workflow_files.py` | Upgrade older local plan and issue CSV files |
| `plan_delegation.py` | Classify rows and propose safe delegation and parallel groups |
| `plan_quality_lint.py` | Lint filled plans for concrete judgment and anchored evidence |
| `read_plan_frontmatter.py` | Read plan metadata |
| `record_test_evidence.py` | Run a verification command and append row-linked evidence |
| `update_issues_csv.py` | Update status with transition validation, evidence gating, and event logging |
| `validate_issue_readiness.py` | Lint issue rows for execution readiness |
| `validate_issues_csv.py` | Validate issue CSV schema, statuses, and traceability |
| `validate_plan.py` | Validate filled plan gates per workflow mode |
| `validate_profile.py` | Validate the project profile against the schema and filesystem |
| `validate_requirement_coverage.py` | Validate that rows cover the plan source IDs |
| `validate_worker_evidence.py` | Require concrete worker evidence before closure |
| `validate_worker_scope.py` | Validate worker changed files against one row scope |
| `validate_workflow.py` | Run workflow static validation and isolated smoke checks |
| `workflow_archive.py` | Preview or archive old local plan and issue CSV pairs |
| `workflow_audit.py` | Report local workflow state |
| `workflow_check.py` | Run plan, CSV, workflow, profile, and language checks |
| `workflow_doctor.py` | Diagnose state, recommend the next action, heal stale locks |
| `workflow_preflight.py` | Run pre-execution checks before changing code |
| `workflow_report.py` | Build a final completion report with evidence enforcement |
| `workflow_status.py` | Report row status and enforce completion when requested |
