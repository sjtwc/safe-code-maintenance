# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Repository groups and recurring schedules for single-repository and multi-repository maintenance.
- Timezone-aware daily, weekly, and custom-interval recurrence with DST handling.
- Idempotent scheduler ticks, a scheduler lease, batch execution, failure isolation, and
  per-repository eligibility checks.
- Operator commands for groups, schedules, batches, and the scheduler.
- Automation audit events, batch summaries, cancellation, and missed-occurrence handling.

## [0.1.0] - 2026-12-02

### Added

- CLI-first autonomous maintenance agent for Python repositories.
- LangGraph run orchestration with explicit nodes, failure branches, and a bounded repair loop.
- SQLite persistence via SQLAlchemy 2.0 and Alembic, including run, candidate, validation, audit,
  guardrail, decision, and artifact records.
- Fork-based Draft PR delivery: the bot reads upstream and writes only to its own fork.
- Hardened Docker sandbox with networked prepare and offline verify phases.
- Dependency-upgrade analysis using PyPI metadata, `pip-audit`, and same-major release selection.
- Targeted bug-fix analysis for deterministic failing checks, with model-guided patches.
- Guardrails for scope limits, protected paths, secret scanning, and prompt-injection defenses.
- Human decision polling with `scm-agent sync`; the agent never merges or marks a PR ready.
- Audit reports, check-log artifacts, recovery, retention, and the `scm-agent` CLI.
- CI quality gates, Docker/E2E tests, secret scanning, and Conventional Commits enforcement.

### Fixed

- Fork synchronization sends the required `branch` body.
- Workspace roots are resolved before cloning so relative paths do not nest the repository.
- Configured checks use a non-login shell so the sandbox virtualenv remains on `PATH`.
- Dependency analysis selects the highest same-major release when PyPI's latest is a new major.
- The secret-scanner package is tracked and scanned in CI.

### Validation

- Live dependency upgrade validated on 2026-12-02: `packaging` 24.0 to 24.2, Draft PR opened from
  the bot fork, upstream `main` unchanged, human closed without merge, run completed
  `closed_unmerged`.
- Live model-backed bug fix validated on 2026-12-02 with `deepseek-flash`: the baseline `pytest`
  check failed, the model patched the failing test target, post-change validation passed, the
  Draft PR was opened and closed by a human, and the run completed `closed_unmerged`.
- Real Docker sandbox and full Draft PR flow are covered by the Docker/E2E suite.
- Deterministic fake-model tests cover the model adapter and prompt-injection defenses.
