# Implementation Plan: Dry-Run Analysis Mode

**Branch**: `004-dry-run-analysis` | **Date**: 2026-12-05 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/004-dry-run-analysis/spec.md`

## Summary

Add an explicit analysis-only mode to the existing run pipeline. A dry-run uses the same detection,
candidate ranking, change generation, guardrails, secret scanning, lockfile handling, and sandbox
validation as a real run, but stops before delivery: it creates no branch, commit, push, fork, or
Draft PR, and works with read-only repository credentials. The result is a persisted, redacted
analysis report with the selected candidate, proposed diff, changed files, risk, validation and
guardrail outcomes, duration, and a clearly labelled Draft PR body preview. The mode is available
for manual, scheduled, and multi-repository runs, and batch summaries distinguish analyzed,
no-candidate, failed, skipped, and guardrail-blocked outcomes.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: Existing stack (LangGraph, Typer, SQLAlchemy/Alembic, Pydantic). No new
runtime dependency. Reuse the existing redaction helper introduced by feature 003 and the existing
sandbox, guardrail, and report services.

**Storage**: Existing SQLite domain store via SQLAlchemy 2.0 and Alembic. Migration
`0004_dry_run_mode` adds `runs.mode`, `runs.analysis_outcome`, `dry_run_reports`,
`schedules.mode`, `scheduled_batches.mode`, and dry-run batch counters.

**Testing**: pytest unit tests for mode validation, state transitions, the remote-write guard,
read-only workspace behavior, report rendering, and redaction; integration tests that run the same
fixture in dry-run and real mode and compare candidate, diff, guardrails, and validation; end-to-end
tests for CLI dry-run, scheduled dry-run, and multi-repository dry-run batches.

**Target Platform**: Single-host Linux/macOS agent with the existing Docker sandbox; GitHub
repositories using read-only or write-capable credentials.

**Project Type**: Single Python CLI application; no new service or frontend.

**Performance Goals**: Dry-run completes within the existing 15-minute target for repositories under
50,000 lines; report generation adds <2 s after validation; batch dry-run keeps per-repository
reports independent and bounded by existing concurrency and time budgets.

**Constraints**: Dry-run MUST perform no remote write action even with write-capable credentials.
It MUST NOT create a branch, commit, push, fork, PR, review, auto-merge, or default-branch change.
It MUST reuse the real pipeline rather than a parallel implementation. Reports and artifacts MUST be
redacted and MUST be labelled as dry-run. The existing per-repository concurrency lock applies.

**Scale/Scope**: Existing manual, scheduled, and multi-repository paths; up to 50 repositories per
batch; one active run per repository; existing retention policy.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Gate | Result | Evidence |
|------|--------|----------|
| I. Code Quality | PASS | Mode is a typed enum on the run model; delivery suppression is centralized in a guard and one terminal stage. No duplicated analysis pipeline. Public CLI and report interfaces are documented. |
| II. Testing Standards | PASS | Unit tests cover mode validation, state transitions, the remote-write guard, read-only workspaces, report rendering, and redaction. Integration tests prove dry-run/real parity. End-to-end tests cover manual, scheduled, and batch dry-runs. Coverage remains at or above 80%. |
| III. User Experience Consistency | PASS | `--mode dry-run` and `--dry-run` use consistent terminology across `run`, `schedule`, and `batch`; reports use one dry-run label and never present a live PR URL. |
| IV. Performance Requirements | PASS | Dry-run shares the existing pipeline and 15-minute target; report generation and batch overhead are bounded. No unbounded collections or new N+1 queries. |
| Quality Gates | PASS | Existing lint, type, test, coverage, secret-scan, and Conventional Commits gates apply unchanged. |
| Development Workflow | PASS | Spec-first workflow, Constitution Check, tasks phase next, PR review, and human merge. |
| Complexity | PASS | No constitution violations. The design adds one mode branch and one terminal stage; complexity tracking is intentionally empty. |

**Gate result**: PASS. No violations require justification.

**Post-design re-check (Phase 1)**: PASS. The design keeps the real pipeline authoritative, adds a
central remote-write guard plus a read-only workspace flag, persists a redacted preview, and leaves
real-run delivery and human-merge guarantees unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/004-dry-run-analysis/
├── plan.md              # This file (/speckit.plan command output)
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   ├── dry-run-mode.md
│   ├── dry-run-report.md
│   ├── dry-run-batch.md
│   └── no-side-effects.md
└── tasks.md             # Phase 2 output (/speckit.tasks command - NOT created here)
```

### Source Code (repository root)

```text
src/scm_agent/
├── domain/
│   ├── enums.py               # RunMode, DryRunOutcome
│   ├── models.py              # MaintenanceRun.mode / analysis_outcome
│   ├── dry_run.py             # DryRunReport, DeliveryPreview models
│   └── state_machine.py       # dry_run.completed transition
├── adapters/
│   ├── github/
│   │   └── dry_run.py         # Remote-write guard proxy
│   ├── persistence/
│   │   ├── models.py          # runs, dry_run_reports, schedules, batches
│   │   └── dry_run_store.py   # Persist and read dry-run reports
│   └── sandbox/
│       └── workspace.py       # read-only workspace mode
├── services/
│   ├── run_service.py         # mode plumbing, dry-run stage, preview
│   ├── batch_executor.py      # dry-run batch outcomes
│   ├── scheduler_service.py   # schedule mode propagation
│   ├── schedule_service.py    # create/update with mode
│   ├── report_service.py      # dry-run report rendering
│   └── dry_run_service.py     # Preview builder and no-side-effect audit
├── agent/graph.py             # dry-run terminal routing
└── cli/commands/run.py        # --dry-run / --mode, status and report output

migrations/versions/
└── 0004_dry_run_mode.py

tests/
├── unit/
│   ├── domain/test_state_machine.py
│   ├── adapters/test_dry_run_host.py
│   ├── adapters/test_workspace.py
│   ├── services/test_dry_run_service.py
│   └── services/test_report_service.py
├── integration/test_dry_run_parity.py
├── integration/test_dry_run_batch.py
├── e2e/test_dry_run_flow.py
└── security/test_dry_run_redaction.py
```

**Structure Decision**: Keep the single-project, ports-and-adapters layout. Mode is a first-class
run attribute rather than a separate command family. `RunService` remains the orchestrator and
chooses the terminal stage from `run.mode`. A `RemoteWriteGuard` proxy wraps `RepositoryHost` for
dry-runs, and `GitWorkspace(read_only=True)` blocks local branch, commit, and push operations as
defense in depth. `ReportService` and a small `DryRunService` build and persist the preview.

## Complexity Tracking

No violations. The Constitution Check passes without exceptions, so no complexity entries are
recorded.
