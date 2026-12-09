# Implementation Plan: Onboarding Diagnostics Mode

**Branch**: `005-onboarding-diagnostics` | **Date**: 2026-12-10 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/005-onboarding-diagnostics/spec.md`

## Summary

Add a read-only onboarding diagnostic that tells a maintainer whether a repository is ready for the
agent before registration, scheduling, or delivery. The diagnostic performs a temporary shallow
clone, then reuses the existing access, scope, check-discovery, dependency detection, protected-path,
secret-scan, and configuration checks. It produces a per-repository report with stable check
identities, severity, status, reason, and remediation, plus an overall status of ready,
ready-with-warnings, blocked, or unavailable. A group mode produces one report per repository and a
fleet summary. No repository code is executed, no model is called, and no remote write, branch,
fork, push, registration, or configuration change occurs.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: Existing stack (Typer, SQLAlchemy/Alembic, Pydantic, PyGithub). No new
runtime dependency. Reuse `CheckDiscovery`, `DependencyService.detect`, `DetectSecretsScanner`,
`protected_paths`, `GitWorkspace`, and the existing report/audit patterns.

**Storage**: Existing SQLite domain store via SQLAlchemy 2.0 and Alembic. Migration
`0005_onboarding_diagnostics` adds `diagnostic_runs` (report JSON, status, timing, scope) and
`diagnostic_audit_events`. Checks are stored inside the report JSON; no per-check table is required
for the first version.

**Testing**: pytest unit tests for each check, status aggregation, severity policy, report
rendering, and redaction; contract tests for the JSON shape and exit codes; integration tests with
local fixture repositories for ready/blocked/warning paths and no-write guarantees; end-to-end tests
for CLI and group diagnostics.

**Target Platform**: Single-host Linux/macOS agent; GitHub repositories with read-only credentials.

**Project Type**: Single Python CLI application; no new service or frontend.

**Performance Goals**: 95% of diagnostics for repositories under 50,000 lines complete within 60
seconds; clone depth and file scans are bounded; fleet diagnostics process repositories within the
existing concurrency and time budgets.

**Constraints**: Read-only; no registration, fork, branch, commit, push, PR, review, merge, or
configuration mutation. No repository code execution and no model call. One report per repository in
a fleet run. Redact tokens, credentials, and private source URLs before persistence or output.

**Scale/Scope**: Repositories up to 50,000 lines; groups up to 50 repositories; one diagnostic per
repository per request.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Gate | Result | Evidence |
|------|--------|----------|
| I. Code Quality | PASS | Checks are isolated, typed, and single-purpose. The diagnostic service composes existing detectors rather than duplicating them. Public CLI and report shapes are documented. |
| II. Testing Standards | PASS | Each check has unit coverage; integration tests use local fixtures and assert no writes; contract tests pin the JSON/exit-code shape; end-to-end tests cover manual and fleet diagnostics. Coverage remains at or above 80%. |
| III. User Experience Consistency | PASS | One terminology set (ready, ready-with-warnings, blocked, unavailable), one remediation format, and consistent human/JSON output across single-repo and fleet diagnostics. |
| IV. Performance Requirements | PASS | Shallow clone, bounded tracked-file enumeration, bounded secret scan, and a configurable diagnostic timeout. No repository code execution or model calls. |
| Quality Gates | PASS | Existing lint, type, test, coverage, secret-scan, and Conventional Commits gates apply unchanged. |
| Development Workflow | PASS | Spec-first workflow, Constitution Check, tasks phase next, PR review, and human merge. |
| Complexity | PASS | No constitution violations. One service, one report model, and one migration; no parallel analysis pipeline. |

**Gate result**: PASS. No violations require justification.

**Post-design re-check (Phase 1)**: PASS. The design keeps the diagnostic read-only, reuses the
same policy sources as real and dry-run paths, persists only redacted evidence, and defines explicit
unavailable/blocking outcomes. Complexity Tracking is intentionally empty.

## Project Structure

### Documentation (this feature)

```text
specs/005-onboarding-diagnostics/
├── plan.md              # This file (/speckit.plan command output)
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   ├── diagnostic-checks.md
│   ├── diagnostic-report.md
│   ├── fleet-diagnostics.md
│   └── read-only-safety.md
└── tasks.md             # Phase 2 output (/speckit.tasks command - NOT created here)
```

### Source Code (repository root)

```text
src/scm_agent/
├── domain/
│   ├── enums.py               # DiagnosticStatus, DiagnosticSeverity, DiagnosticScope
│   └── diagnostics.py         # DiagnosticCheck, RepositoryDiagnostic, FleetDiagnosticSummary
├── services/
│   ├── diagnostic_service.py  # Orchestrates clone, checks, aggregation, cleanup
│   └── diagnostic_checks.py   # Individual read-only checks and remediation catalog
├── adapters/
│   ├── persistence/
│   │   ├── models.py          # diagnostic_runs, diagnostic_audit_events
│   │   └── diagnostic_store.py# Persist and read diagnostic reports/audit events
│   └── sandbox/
│       └── workspace.py       # Reuse read-only clone/cleanup
├── config.py                  # max_repository_lines, diagnostic timeout/scan bounds
├── cli/
│   ├── commands/repo.py       # repo doctor --repo/--group
│   └── context.py             # Wire DiagnosticService/DiagnosticStore
└── services/report_service.py # Optional diagnostic rendering helpers

migrations/versions/
└── 0005_onboarding_diagnostics.py

tests/
├── unit/
│   ├── services/test_diagnostic_service.py
│   ├── services/test_diagnostic_checks.py
│   └── adapters/test_diagnostic_store.py
├── contract/test_cli_repo_doctor.py
├── integration/test_diagnostic_ready.py
├── integration/test_diagnostic_blocked.py
├── integration/test_diagnostic_fleet.py
├── e2e/test_diagnostic_flow.py
└── security/test_diagnostic_redaction.py
```

**Structure Decision**: Keep the single-project, ports-and-adapters layout. `DiagnosticService`
performs a read-only shallow clone and runs a fixed, ordered catalog of checks. Checks are pure
functions over the cloned workspace plus read-only host/store metadata, which makes them
independently testable. The CLI exposes one `repo doctor` entry point for a repository or an
existing group, and persistence records only the redacted report and audit trail.

## Complexity Tracking

No violations. The Constitution Check passes without exceptions, so no complexity entries are
recorded.
