# Product Design Judgment

Use this reference for PRD-heavy requests, user/admin workflow changes, UI or Figma work, touchpoint content, feature scope decisions, and any task where implementing the literal request may not produce the best product outcome.

## Product Judgment Gate

Before finalizing a `standard` or `prd-strict` plan for product-facing work, answer these points from repository facts and the user's request:

- User problem: the concrete user, admin, or operator problem being solved.
- Target context: who uses the changed surface, when they use it, and what they need to decide or complete.
- Primary journey: the shortest complete path from entry point to successful outcome.
- Product value: why the change is worth doing now and what observable improvement should exist after completion.
- Simplicity boundary: the smallest complete behavior that solves the problem without speculative expansion.
- UX state coverage: loading, empty, success, error, unauthorized, forbidden, permission, and recovery states that can occur.
- Design tradeoffs: what is intentionally optimized, deferred, or preserved.
- Non-goals: adjacent features or redesigns that should not be pulled into the current work.
- Success evidence: checks, screenshots, manual steps, or user-visible outcomes that prove the product behavior works.

If a product decision cannot be resolved from the repo or prompt, ask the user before building. If the default is obvious and reversible, state the assumption and continue.

## Design Layer Review

For UI, Figma, email, public copy, dashboard, assessment, subscription, referral, badge, leaderboard, admin, or operational views, review the plan for:

- Information architecture: the most important information appears first and secondary details do not compete with primary actions.
- Interaction clarity: controls, affordances, labels, and state transitions match what the user is trying to do.
- Visual hierarchy: typography, spacing, contrast, and grouping support scanning without decorative clutter.
- Workflow continuity: the user can enter, complete, recover from errors, and leave the flow without dead ends.
- Product tone: copy and visual treatment match the surface's context, consumer or operational.
- Responsive behavior: mobile, desktop, and wide layouts preserve content priority and avoid overlap or overflow.
- Operational density: operational screens stay dense, predictable, and task-focused instead of marketing-like.

## Anti-Patterns

Avoid these product-design failures:

- Implementing a literal request while missing the user outcome it is meant to serve.
- Adding a broad redesign when a focused workflow repair is enough.
- Treating Figma as fixed pixels while ignoring responsive behavior, data states, or interaction flow.
- Treating a UI as complete when only the happy path is visible.
- Adding explanatory in-app text to compensate for unclear interaction design.
- Letting persona scores replace concrete product reasoning, repository facts, or observable evidence.

## Plan Output

Record the product judgment in the plan's `## Product Design Judgment` section. Keep it concise. Use `N/A` only when the task is truly non-product-facing, such as a narrow script or validation-only workflow change.
