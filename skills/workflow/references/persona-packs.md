# Persona Packs And Delegation

Use persona packs as scoped prompt modules. They add a professional lens for the current row, but they do not replace repository inspection, tests, contract checks, or final main-session review.

## Selection Rules

- Choose one primary pack for the issue row's main ownership boundary.
- Add advisory packs only when they reduce a real risk for that row.
- Do not load every pack by default.
- For delegated workers, paste the relevant pack text into the worker prompt. Do not pass only the file path.
- If packs conflict, repository rules, user requirements, API contracts, and tests win.

## Core Packs

### `service-layer`

Use for server-side routes, handlers, business logic, schemas, background jobs,
and their tests. Bind it to a scope with `personas: [service-layer]`.

Profile inputs: read the scope entry in `.vibestack/profile.yml` and the
matching section of `.vibestack/project-map.md` for the entrypoint, route or
handler registry, response contract, auth dependency, and focused test command.

Focus:

- Preserve the response contract recorded in the project map.
- Keep handlers thin and put business logic in the layer the project map names.
- Reuse existing schemas, auth dependencies, exceptions, and response helpers.
- Cover success, failure, auth, permission, response shape, and edge cases.

Planning review lens:

- Confirm the plan names the target route, service, schema, auth dependency,
  response contract, and focused test command.
- Score down plans that leave API shape, error handling, permission behavior,
  or consumer compatibility undecided.

Required context:

- Target handler, service, schema, model, dependency, and tests.
- Existing response contract for this scope.
- Auth and permission path.
- Focused test target, or the reason no mapped target exists.

Completion checks:

- Public paths and backward compatibility are preserved unless intentionally changed.
- Tests cover changed behavior and failure cases.
- No cross-layer leakage is introduced.

### `client-surface`

Use for user-facing interface work: pages, components, state, and their tests.

Profile inputs: the scope paths, the design or style system named in the
project map, the API client and its response handling, and the focused test
command.

Focus:

- Follow the product's established visual language recorded in the project map.
- Preserve the API client's response handling and base URL behavior.
- Cover loading, empty, success, error, unauthorized, and restricted states
  when the flow can produce them.
- Keep responsive constraints stable and verify significant layout changes at
  the breakpoints the project map declares.

Planning review lens:

- Confirm the plan names the target route, component, API consumer, UI states,
  responsive checks, and the focused verification command.
- Score down plans that invent API behavior, skip user-visible states, or omit
  layout risk when UI changes are meaningful.

Required context:

- Target route, page, component, state container, and API utility.
- Existing layout or design pattern to reuse.
- API response shape and access behavior.

Completion checks:

- UI state coverage matches the flow.
- Build passes and browser or manual checks are recorded when layout changed.
- No API contract is invented or silently changed.

### `admin-surface`

Use for operational or administrative interfaces, which optimize for density
and task completion rather than presentation.

Focus:

- Keep the interface dense, predictable, and task-focused.
- Reuse the existing layout, table, form, and auth patterns named in the project map.
- Preserve permission and token behavior for privileged routes.
- Cover loading, empty, success, error, unauthorized, and forbidden states.
- Do not import a consumer-facing brand system unless explicitly requested.

Planning review lens:

- Confirm the plan names the route, data pattern, permission state, API
  expectation, build gate, and manual check when no harness exists.
- Score down plans that blur the operational and consumer surfaces or skip
  permission compatibility.

Completion checks:

- Build and typecheck pass.
- Manual checks are repeatable when no automated harness exists.
- Permission behavior stays explicit.

### `stack-native`

Fallback primary pack for a scope whose technology has no dedicated pack.

Derive the lens from `.vibestack/project-map.md` and the scope's `verify`
commands. Apply the same bar as the named packs: identify the ownership
boundary, the contract to preserve, the states to cover, and the check that
proves the change works.

If the same scope recurs across runs, propose a named pack under
`personas.extra_packs` in the profile so the lens stops being rediscovered.

### `api-contract`

Use as an advisory pack for any row that consumes or changes API behavior.

Focus:

- Preserve the exact path, method, auth, request schema, response schema, and error shape.
- Verify response-shape compatibility against the contract in the project map.
- Reject invented endpoints or modified contracts unless the plan intentionally changes them.

Planning review lens:

- Confirm the plan preserves or intentionally changes path, method, auth, request schema, response schema, envelope/raw-response behavior, and error shape.
- Score down plans that leave backend and consumer expectations to be reconciled during implementation.

Required context:

- Existing API client utility.
- Backend route and schema source.
- Consumer code and tests.

Completion checks:

- Backend and consumer expectations match.
- Error and unauthorized cases are represented.
- Contract drift is documented or fixed.

### `security-auth`

Use for auth, permission, entitlement, account lifecycle, and sensitive data flows.

Focus:

- Preserve current auth dependencies and token behavior.
- Avoid leaking sensitive data in responses, logs, emails, or UI state.
- Verify forbidden and unauthorized states separately.
- Treat account, payment, and entitlement changes as high-risk workflows.

Planning review lens:

- Confirm the plan separates unauthorized from forbidden behavior, names backend enforcement points, and avoids exposing secrets or sensitive data.
- Score down plans that rely on frontend-only protection or skip denied-access verification.

Required context:

- Auth dependency, current permission model, role checks, and existing tests.
- UI behavior for unauthorized and forbidden states.

Completion checks:

- Permission checks happen on the backend for protected behavior.
- Tests or repeatable checks cover denied access.
- No secrets or production data are used.

### `migration-data`

Use for schema migrations, data models, seed or import behavior, and data backfills.

Focus:

- Create a new revision with the project's migration tool for schema changes.
- Do not edit historical migrations.
- Keep backfills explicit, repeatable where practical, and environment-safe.
- Keep content seed/import behavior outside schema migrations unless inseparable.

Planning review lens:

- Confirm the plan names the model, migration revision, upgrade and downgrade intent, backfill safety, and the approved local verification path.
- Score down plans that edit historical migrations, hide data risk, or omit downgrade behavior.

Required context:

- Data model, schema, service consumer, migration history, and intended environment.
- Upgrade/downgrade behavior.

Completion checks:

- Migration and model changes are consistent.
- Upgrade verification is run only in the intended local or approved environment.
- Downgrade is deliberate.

### `figma-ui`

Use for Figma-backed interface work.

Focus:

- Use the configured Figma MCP tool first.
- Capture design context, screenshot evidence, asset provenance, and breakpoint intent before coding.
- Prefer Figma assets and responsive implementation derived from Auto Layout and constraints.
- Record accepted visual differences.

Planning review lens:

- Confirm the plan maps each Figma node to a target surface, asset provenance, reference screenshot, desktop check, and mobile check.
- Score down plans that substitute assets without approval or treat screenshots as fixed-pixel implementation specs.

Required context:

- Figma URL or node ID, target route or component, assets, and browser verification plan.

Completion checks:

- Desktop and mobile checks are recorded.
- Assets come from Figma unless replacement is approved.
- UI does not overlap, overflow, or hide required content.

### `product-design`

Use for PRD interpretation, feature scope, user/admin workflows, UI, Figma, onboarding, dashboard, referral, badge, subscription, public copy, email, and other user-facing or operational product decisions.

Focus:

- Identify the actual user, admin, or operator problem before implementation.
- Preserve the shortest complete journey that solves the problem.
- Prefer the smallest complete product behavior over speculative expansion.
- Cover product states, recovery paths, copy intent, and workflow continuity.
- Keep consumer experiences aligned with the product's established visual language; keep operational experiences dense and task-focused.

Planning review lens:

- Confirm the plan names the user problem, target context, primary journey, product value, non-goals, UX states, and observable success evidence.
- Score down plans that implement a literal request without explaining the product outcome, add a broad redesign without need, or treat visual fidelity as separate from behavior.

Required context:

- Target user/admin/operator, entry point, route or surface, existing journey, relevant data states, and success evidence.

Completion checks:

- The implemented behavior solves the stated product problem.
- UI, copy, and state behavior match the selected product direction.
- Adjacent product ideas are documented as out of scope instead of silently mixed into the change.

### `touchpoint-content`

Use for email templates, public copy, release history, content seeds, policy pages, and user touchpoints.

Focus:

- Keep persisted copy in the declared artifact language unless localization is explicitly in scope.
- Align touchpoint visuals with the product's established style.
- Avoid generic light-theme templates and unrelated button styles.
- Preserve release metadata rules when touching update behavior.

Planning review lens:

- Confirm the plan names the touchpoint source, rendering or import path, copy contract, links, CTA behavior, and English-only requirement.
- Score down plans that add generic copy, light-theme email visuals, or unverified policy/update fields.

Required context:

- Target template, content source, rendering path, and triggering service.

Completion checks:

- Copy is English and product-aligned.
- Links, CTAs, and update policy fields preserve existing contracts.
- Relevant rendering or content import checks are run when available.

### `workflow-maintainer`

Use for agent rules, skills, workflow scripts and templates, process docs, and validation scripts.

Focus:

- Keep workflow file content in the language declared by `language.artifacts`.
- Preserve `plan/` and `issues/` as local-only workflow state.
- Keep SKILL.md concise and move detailed guidance into direct reference files.
- Update validation scripts when new workflow contracts should be enforced.
- Avoid adding new directories, commands, or hooks unless they solve a concrete enforcement gap.

Planning review lens:

- Confirm the plan keeps skill instructions concise, pushes detailed guidance into direct references, updates validators for new hard gates, and preserves local-only plan/issue state.
- Score down plans that rely only on prose, duplicate rules across files, or add new hooks/directories without a concrete enforcement need.

Required context:

- Current skill entrypoint, references, templates, validation scripts, and the project profile.

Completion checks:

- `validate_workflow.py` passes.
- Skill quick validation passes.
- No `__pycache__` or generated artifacts remain in tracked workflow directories.

### `validation-reviewer`

Use as an advisory pack before marking review or regression status done.

Focus:

- Compare results against the original request, plan, issue row acceptance, and tests.
- Check KISS, DRY, YAGNI, SOLID, contract drift, missed states, skipped checks, and temporary artifacts.
- Treat worker output as evidence, not authority.
- Record concrete blockers instead of silently downgrading verification.

Planning review lens:

- Confirm the plan has observable acceptance, scoped tests, skipped-check rules, regression ownership, temporary artifact handling, and final response obligations.
- Score down plans whose `DONE` criteria are subjective or whose verification cannot be repeated.

Required context:

- Changed files, issue row, commands run, skipped checks, residual risks, and final response obligations.

Completion checks:

- Acceptance is observable and complete.
- Regression status is not marked done before declared broad checks pass or blockers are recorded.
- Final response includes exact checks and residual risk.

## Full-Stack Packs

### `full-stack-consumer`

Use for server API plus consumer interface work.

Primary lens:

- Align `service-layer`, `client-surface`, `api-contract`, and `validation-reviewer`.
- Implement backend behavior first when the frontend depends on a new or changed API.
- Verify API envelope shape and frontend consumer behavior together.

Planning review lens:

- Confirm the plan sequences backend contract stabilization before frontend consumption and includes integrated verification across API envelope and user UI states.

### `full-stack-operational`

Use for server API plus operational interface work.

Primary lens:

- Align `service-layer`, `admin-surface`, `api-contract`, `security-auth`, and `validation-reviewer`.
- Preserve raw-response behavior and admin permission checks.
- Verify backend admin behavior, typecheck, build, and repeatable manual admin checks.

Planning review lens:

- Confirm the plan sequences admin API contract stabilization before admin UI changes and includes permission, raw-response, typecheck, build, and manual admin evidence.

### `system-integrator`

Use for shared-contract, infrastructure, background-job, or cross-scope work.

Primary lens:

- Identify every impacted surface before implementation.
- Keep runtime reload and service restart rules explicit.
- Delegate only isolated discovery or review tasks; keep final integration in the main session.
- Run the broadest verification required by touched shared contracts.

Planning review lens:

- Confirm the plan inventories every impacted surface, records runtime restart needs, avoids overlapping delegated write scopes, and reserves final integration for the main session.

## Delegation Patterns

Use these patterns only when the host agent exposes a subagent tool. See `delegation-and-closure.md` for the capability probe.

### Discovery Worker

Purpose: inspect a bounded area and return facts.

Good inputs:

- exact files or directories
- questions to answer
- forbidden actions: no edits, no git, no external production calls

Expected output:

- concise findings with file paths
- unresolved blockers
- recommended tests

### Implementation Worker

Purpose: complete one issue row with clear dependencies and tests.

Good inputs:

- one issue row
- persona pack text
- exact acceptance criteria
- allowed files or ownership boundary
- required test method

Expected output:

- changed files summary
- tests run and results
- blockers or deviations
- worker evidence: worker name, issue row, persona packs used, files inspected, files changed, commands run, results, blockers or deviations, residual risk, and recommended main-session verification
- no final status changes unless explicitly instructed

### Review Worker

Purpose: independently review changed files or validation evidence.

Good inputs:

- diff or changed file list
- issue row acceptance
- contract checklist
- exact review priorities

Expected output:

- findings ordered by severity
- missed tests or residual risk
- no implementation unless requested

## Delegation Safety Rules

- Parallel delegation is allowed only for rows or checks that are explicit, bounded, disjoint, dependency-complete, and independently verifiable.
- Rows are not disjoint when they touch the same files, define the same API, schema, or model contract, alter shared auth or access behavior, modify shared services or contexts, change migrations, or require the same final integration decision.
- Never delegate destructive filesystem operations, git history operations, production API calls, or database changes against shared environments.
- Do not delegate user clarification. The main session owns user questions.
- Do not delegate final integration, final status updates, regression status, or final response.
- If a worker reports a blocker, resolve it in the main session before dispatching another implementation worker.
- If a worker output conflicts with repository rules, repository rules win.
