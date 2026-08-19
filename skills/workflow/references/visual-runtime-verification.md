# Visual Runtime And Verification Details

Use this reference for Figma-backed work, visual/browser verification, and local runtime reload decisions. Use `testing-policy.md` as the authority for scope-based verification matrices and complexity scaling.

## Figma Development Rule

When the user provides a Figma link, Figma node ID, or command-line content that references Figma, use the configured Figma MCP server first. Confirm that the Figma MCP tooling is available before implementation. If it is unavailable, explain the blocker and request screenshots, exported assets, or another accessible design source.

Before coding from Figma, summarize design structure, component hierarchy, interaction states, visual tokens, asset sources, Auto Layout, constraints, grids, frame sizes, and breakpoint intent. Prefer Figma-provided assets and responsive implementation derived from design intent over fixed-pixel screenshot copying.

For Figma implementation tasks, use a strict fidelity gate:

- Assign each requested Figma URL or node a stable source ID such as `F1`, `F2`, or `F3`.
- Capture Figma node data and a reference screenshot before coding; store temporary references under the profile's `project.artifacts_dir`.
- Record the target route, component, modal, or asset for each Figma source ID in the plan and issue CSV.
- Download required Figma assets instead of generating substitutes unless the user explicitly approves a replacement.
- After implementation, capture desktop and mobile browser screenshots or repeatable browser checks for every changed Figma-backed surface.
- Record accepted visual differences, missing Figma data, tool blockers, and asset provenance before marking the row done.

## Scope Verification Defaults

Use `testing-policy.md` for scope matrices, complexity scaling, strong-verification rules, and frontend coverage or E2E opt-in behavior. This file adds only the extra Figma and runtime verification rules below.

## Figma Verification Bar

When Figma implementation is in scope, the verification bar also includes Figma MCP inspection, reference screenshot capture, asset provenance review, desktop browser inspection, mobile browser inspection, and a final note for any accepted mismatch. Skip only with a concrete tool, access, or environment blocker.

## Local Runtime Reload Rules

Hot reload of ordinary source files is not a substitute for rebuilding when a
startup-time input changes.

Read `runtime.rebuild_command` and `runtime.reload_notes` from
`.vibestack/profile.yml`. Run the rebuild command when the task changes any
input the profile lists, typically:

- Environment files, container definitions, or process commands.
- Dependency manifests or packages installed at image build time.
- Background worker registration, scheduled jobs, or queue routing.
- Any code path loaded only during process startup.

When the profile declares no rebuild command, record in the plan how the change
was made effective before verification ran.
