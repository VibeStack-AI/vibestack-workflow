# Contract Checklists

Use these checklists when planning and reviewing implementation rows.

## Complete-First Review

- The implementation satisfies the full requested user/admin/system workflow, not only the first happy path.
- Every impacted surface from the plan is updated or explicitly ruled out with a reason.
- Loading, empty, success, error, unauthorized, forbidden, and permission states are handled when the flow can produce them.
- Tests, builds, E2E, browser checks, or repeatable manual steps cover the changed behavior.
- Skipped checks have concrete blockers and residual risk.

## Optimization Review Checklist

- Backend service logic avoids duplicated branches, unused helpers, and one-off abstractions when existing services or schemas fit.
- Interface consumers avoid duplicated API clients, stale state, unused UI branches, and copied loading or error handling.
- Shared schemas, response shapes, and auth or permission expectations do not drift across scopes.
- New abstractions have a current need and reduce real duplication or complexity.
- Optimization stays scoped to the current request and does not refactor unrelated behavior.

## Profile-Gated Checklists

Apply a section only when the row's `Contract domains` or the project map says
it is relevant. Skip the rest without comment.

## API Contract (`api`)

- The path, method, and auth requirement are unchanged unless intentionally changed.
- Success responses match the shape recorded in the project map.
- Error responses carry a stable status, message, and payload shape.
- Every consumer named in the project map still parses the response correctly.
- Deprecated or legacy paths remain compatible when the project map lists them.

## Auth And Permissions (`auth`)

- Distinct principals (end user, operator, anonymous) are not conflated.
- Token issue, refresh, expiry, and protected-route behavior stay covered.
- Unauthorized and forbidden are verified as separate outcomes.
- Enforcement happens server-side, not only in the interface.

## Data Model And Migrations (`data-model`)

- Model changes and migration revisions ship together.
- Historical migrations are not edited; new changes get a new revision.
- Generated migrations are reviewed for empty, unrelated, or incorrect operations.
- Existing databases are not migrated without explicit environment confirmation.
- Backfills are explicit and repeatable where practical.
- Rollback or recovery notes exist for risky schema or data changes.

## Shared Services (`shared-service`)

- Every consumer of the changed service is identified before the change.
- Behavior changes are additive, or every consumer is updated in the same run.
- Configuration and dependency wiring stay consistent across consumers.

## Background Jobs

- Task names, schedules, queues, and idempotency expectations remain stable.
- Retry and failure behavior is explicit for non-trivial work.
- Verification covers registration or a focused unit path.
- The worker process is restarted when registration or schedule changed.

## Storage And Uploads

- Existing storage abstractions and settings are reused.
- Validation preserves size, type, and permission checks.
- Public or signed URL behavior stays compatible with consumers.
- Tests cover success, missing object, and provider failure where practical.

## Touchpoints And Content

- Persisted copy matches the declared artifact language.
- Templates follow the product's established style rather than a library default.
- Links, calls to action, and expiry behavior stay compatible.
- Delivery failures do not block unrelated flows.

## Interface Surfaces

- Loading, empty, success, error, and unauthorized states are covered.
- Layouts avoid overlap and overflow at the declared breakpoints.
- Existing components are reused where practical.
- Mutations have confirmation, error, and success states.
- Manual checks are documented when no automated harness exists.
