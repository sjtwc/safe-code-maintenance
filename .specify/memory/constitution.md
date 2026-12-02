# Safe Code Maintenance Constitution

## Core Principles

### I. Code Quality

Code MUST pass all configured linters, formatters, and static analysis with zero errors and
zero new warnings before merge. Every module MUST have a single, stated responsibility, and
functions MUST stay small enough to read in one sitting. Duplicated logic appearing in three
or more places MUST be extracted into a shared, tested unit. Public interfaces MUST be
documented, and non-obvious decisions MUST explain *why* rather than *what*. Dead code,
commented-out code, and committed secrets are prohibited. Configuration MUST come from
environment-specific sources, never from hard-coded credentials.

**Rationale**: This project exists to make code changes safe. Readable, warning-free,
duplicate-free code lowers the cost and risk of every future maintenance task.

### II. Testing Standards

Every behavior change MUST ship with automated tests, and no change may merge without them.
Each bug fix MUST first add a regression test that reproduces the defect and fails before the
fix. Unit tests MUST cover pure logic and edge cases; integration tests MUST cover module
boundaries, contracts, and persistence; end-to-end tests MUST cover critical user journeys.
Tests MUST be deterministic, independently runnable, and free of shared mutable state, and the
unit suite SHOULD complete in under 60 seconds. Changed lines MUST be covered by at least one
automated test, and total line coverage MUST remain at or above 80%.

**Rationale**: Tests are the executable specification of safe maintenance. Test-first fixes
prevent regressions and make intent reviewable.

### III. User Experience Consistency

Every user-facing surface MUST use the project's single design system for color, typography,
spacing, and component behavior. Identical actions MUST use identical controls, labels, and
outcomes across surfaces, and terminology MUST be consistent everywhere. Error messages MUST
be human-readable, actionable, and free of raw stack traces or internal identifiers.
Accessibility MUST meet WCAG 2.1 AA, including keyboard navigation, focus visibility, and
screen-reader labels. Every data-driven view MUST define explicit loading, empty, and error
states.

**Rationale**: Consistent interaction and accessible defaults reduce user error and support
burden, and they prevent maintenance work from silently degrading the experience.

### IV. Performance Requirements

Each feature MUST define measurable performance budgets in its plan before implementation, and
those budgets MUST be verified in CI before merge. As a default baseline, user interactions
MUST respond within 100 ms, API requests MUST meet a p95 latency of 200 ms or less, and page
loads SHOULD reach interactive state within 2 seconds on the target platform. Code MUST avoid
N+1 queries, MUST paginate unbounded list endpoints, and MUST NOT retain unbounded data in
memory. A regression exceeding 10% against an established baseline MUST block merge unless
justified in writing and approved during review. Optimization MUST follow measurement;
performance-sensitive paths MUST have benchmarks.

**Rationale**: Performance is a correctness property for users. Explicit budgets make
regressions visible and keep maintenance from eroding responsiveness.

## Quality Gates

The following gates apply to every change and are enforced in CI and review:

- Formatting, linting, and static analysis pass with no errors and no new warnings.
- All required tests pass, changed lines are covered, and total coverage is at or above 80%.
- Accessibility checks pass the WCAG 2.1 AA baseline for user-facing changes.
- Declared performance budgets pass, or a documented exception is approved.
- No secrets, credentials, or sensitive data are present in code, logs, or tests.
- All commit messages conform to the Conventional Commits 1.0.0 specification.

## Development Workflow

Work proceeds from a feature specification through a plan to tasks and implementation, in that
order. Plans MUST include a Constitution Check and MUST record any justified complexity in the
Complexity Tracking table. Reviewers MUST verify every Quality Gate and MUST block changes that
violate this constitution unless an approved amendment is in place. Bug fixes follow the
red-green-refactor cycle, and each fix links to its regression test. Merges to the main branch
require at least one approving review and a green CI run.

All commits MUST follow the Conventional Commits 1.0.0 specification using the form
`<type>[optional scope][!]: <description>`. Permitted types are `feat`, `fix`, `docs`, `style`,
`refactor`, `perf`, `test`, `build`, `ci`, `chore`, and `revert`. Breaking changes MUST be
marked with `!` before the colon and MUST include a `BREAKING CHANGE:` footer describing the
impact. Descriptions MUST be imperative, concise, and no longer than 72 characters. Commit
messages MUST be validated automatically by a commit-msg hook or CI check, and non-conforming
messages MUST be rejected.

## Governance

This constitution supersedes conflicting team practices, and all plans, tasks, and reviews MUST
verify compliance. Amendments require a documented proposal describing the change, its
rationale, and a migration plan for any behavior that becomes non-compliant. Amendments MUST be
approved by project maintainers and MUST update this document in the same change set.

Versioning follows semantic versioning: MAJOR for backward-incompatible removals or
redefinitions of principles, MINOR for new principles or materially expanded guidance, and
PATCH for clarifications and non-semantic refinements. Every amendment MUST record the version
bump, the ratification date, and the last-amended date in ISO `YYYY-MM-DD` format. Compliance
MUST be reviewed at every pull request and at least once per year, or after any significant
incident, whichever comes first. Unjustified complexity or gate bypasses MUST be rejected.

**Version**: 1.1.0 | **Ratified**: 2026-12-02 | **Last Amended**: 2026-12-02
