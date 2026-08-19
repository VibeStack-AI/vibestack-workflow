# Delegation And Closure Details

Use this reference when planning worker delegation, building worker prompts, updating local issue status, running workflow hooks, or auditing local workflow state.

## Subagent Delegation Contract

Use subagents as bounded workers only when the host agent exposes a delegation
tool. Probe in this order and stop at the first hit:

- A tool for spawning subagents in the current tool list, such as `Agent` or `Task`.
- A tool-discovery mechanism, if the host provides one, searched for
  `multi-agent spawn sub-agent delegate task`.
- No delegation available: continue in the main session and record the fallback
  in the plan and final response.

Effort per worker follows `model-adaptation.md`: bounded implementation workers
run at the balanced tier, independent reviewers at the frontier tier.

Delegate only when the work has a clear boundary and verifiable output:

- independent repo reconnaissance or contract inventory
- focused code review of changed files
- test-target discovery or validation log analysis
- Figma or API documentation extraction
- one isolated implementation row whose dependencies are complete and whose acceptance criteria are explicit

Parallel delegation is allowed only for rows or checks that are explicit, bounded, disjoint, dependency-complete, and independently verifiable. Rows are not disjoint if they touch the same files, define the same API, schema, or model contract, alter shared auth or access behavior, modify shared services or contexts, change migrations, or require the same final integration decision.

Keep work in the main session when it involves high-risk operations, database migrations against a real environment, production APIs, secrets, unclear product choices, broad cross-surface coordination, final integration, or final user-facing reporting.

## Worker Handoff Requirements

Before dispatching a worker, the orchestrator must provide:

- selected persona pack text and any advisory pack text
- exact files, requirements, issue row, acceptance criteria, and test method
- host repository rules that affect the row
- allowed and forbidden actions, including no git commit, push, or reset
- expected output artifacts and concise completion format

Each worker must return worker evidence with worker name, issue row, persona packs used, files inspected, files changed, commands run, results, blockers or deviations, residual risk, and recommended main-session verification.

After a worker returns, the main session must verify the output against the issue row, changed files, tests, contracts, and original request before marking any status `DONE`. Worker output is evidence, not authority.

Issue CSV status update commands must be serialized by the main session. Do not run multiple `update_issues_csv.py` commands against the same CSV in parallel. To start approved parallel rows, run one command with `--start-parallel "A1|A2"`; the helper validates the batch with the delegation planner, refuses unsafe groups unless `--force-parallel --reason` is given, and records multiple `Dev_Status = DOING` rows through the same lock-protected write. Every status change is appended to `issues/<stem>.events.jsonl` with timestamp and actor; pass `--actor worker:<name>` when applying a worker-driven update so the event log attributes it correctly.

## Delegation Planner

Run `plan_delegation.py` before dispatching workers when more than one row might be delegated or parallelized. Use its output as a planning aid, not as an override of repository risk judgment.

Safe worker candidates usually have:

- completed dependencies
- non-overlapping file ownership
- no shared `Contract domains:` value (api, auth, data-model, shared-service) with another batch row
- acceptance evidence that can be verified independently
- a row-level test method that does not require broad final integration

Rows that fail these checks stay in the main session. Risk classification is driven by `Files` paths and the explicit `Contract domains:` Notes field; advisory token matches are reported as warnings for human review, not as blockers.

Record meaningful verification commands with `record_test_evidence.py`; `update_issues_csv.py` requires passing recorded evidence (or an explicit `--manual-evidence`/`--skip-evidence --reason` waiver) before `Dev_Status = DONE`, and `workflow_report.py --require-evidence` enforces the same bar at closure.

Use `plan_delegation.py --batch "A1|A2"` or `workflow_preflight.py --batch "A1|A2"` before marking multiple rows `DOING`. Batch validation rejects overlapping file ownership, same-batch dependencies, rows that are not worker-safe, and shared contract domains such as API contracts, auth/access, data models, migrations, and shared services.

After a worker returns, run `validate_worker_scope.py` for that row with either explicit `--changed-file` values or `--from-git`. Do not accept worker output until changed files are inside the row `Files` scope and sensitive paths have main-session review.

## Worker Prompt Modes

`build_worker_prompt.py` defaults to compact persona mode. Compact mode includes only the persona sections that a worker needs for bounded execution: focus, required context, and completion checks.

Use `--full-persona` only when the worker needs the full planning and review lens from the persona pack. Full mode is useful for independent plan review, broad code review, or ambiguous rows, but it increases prompt size and can dilute the row boundary.

## Hook Guardrails

The package ships an optional Stop hook at `hooks/workflow-stop-check.py`. It
is installed only with `install.sh --with-hooks` and must be wired into the
host agent's hook configuration by the adopting repository.

- The hook runs workflow checks when workflow or hook files changed.
- The hook reports active local workflows from the newest issue CSV.
- Set `VIBESTACK_WORKFLOW_HOOK_REQUIRE_COMPLETE=1` only when active local workflows should fail the Stop hook if incomplete.
- Hooks are a safety net, not a replacement for running explicit validation commands from the plan.

## Local Workflow Audit

Use `workflow_audit.py --current-only --quiet` for a low-noise view of the newest local workflow state.

Use full audit output only when diagnosing stale historical plans, orphaned issue CSVs, or lock files. Add `--ignore-stale` when old incomplete local files are expected and should not be treated as a current problem.
