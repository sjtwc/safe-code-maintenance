# Implementation Plan: Scheduled Multi-Repository Runs

**Branch**: `002-scheduled-multi-repo-runs` | **Date**: 2026-12-03 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-scheduled-multi-repo-runs/spec.md`

## Summary

Add a scheduling and batch-orchestration layer on top of the existing single-repository agent.
Operators define explicit repository groups and recurring schedules. An idempotent scheduler tick
creates one batch per due occurrence, with one item per eligible repository. A bounded batch
executor runs those items through the existing `RunService`, preserving the Draft-PR-only and
human-merge guarantees. Scheduling is timezone-aware, starts paused, and records every skip,
failure, cancellation, and deferral in an automation audit trail.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: Existing stack (LangGraph, SQLAlchemy 2.0, Alembic, Typer, PyGithub,
Docker SDK, Pydantic v2, `structlog`, `tenacity`, `detect-secrets`). New scheduling logic uses the
Python standard library only: `zoneinfo` for timezone-aware recurrence and `concurrent.futures`
for the bounded batch executor. No new third-party scheduler dependency.

**Storage**: SQLite via SQLAlchemy 2.0 and Alembic. New tables for repository groups, schedules,
scheduled batches, batch items, automation audit events, and a scheduler lease. Existing run,
candidate, validation, guardrail, and artifact tables remain unchanged.

**Testing**: pytest with `freezegun` and a fake clock for recurrence/DST tests; SQLite integration
tests for scheduling and idempotency; contract tests for the new CLI commands; concurrency tests
with fake runs; Docker/E2E tests for a scheduled batch. Coverage gate remains 80%.

**Target Platform**: Single-host Linux or macOS scheduler/worker process with the existing Docker
sandbox and GitHub fork-based delivery.

**Project Type**: Single Python CLI application plus a long-running scheduler process.

**Performance Goals**: Scheduler tick p95 <200 ms when no schedules are due and <2 s with 100 due
schedules; 95% of batches start within 5 minutes of their due time; 50 repositories per batch with
4 concurrent runs; per-repository run remains within the existing 15-minute Draft PR target;
indexed due-schedule and batch-item queries; catch-up is capped at 24 missed occurrences per tick.

**Constraints**: One scheduler lease at a time; one active run per repository; existing no-merge
and guardrail rules apply without exception; schedules are minimum one hour apart; new schedules
start paused; missed occurrences use a one-hour grace window; no organization-wide repository
discovery; no cross-repository Draft PR.

**Scale/Scope**: Up to 100 schedules, 50 repositories per batch, 4 concurrent runs, one operator,
90-day batch/audit retention, and a single scheduler host for version 1.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Gate | Result | Evidence |
|------|--------|----------|
| I. Code Quality | PASS | Recurrence/timezone logic is isolated in a single domain module; scheduling, batch, and executor services have one responsibility each; typed models and documented contracts; no duplicated scheduling logic. |
| II. Testing Standards | PASS | Unit tests cover recurrence, DST, idempotency, eligibility, failure isolation, cancellation, and concurrency. SQLite integration and CLI contract tests cover persistence and commands. An end-to-end scheduled batch test covers the full flow. Coverage stays at or above 80%. |
| III. User Experience Consistency | PASS | New commands follow the existing grammar and output conventions, support human and JSON output, define empty/error states, and show actionable skip/failure reasons. Pause/resume/cancel behavior is consistent and auditable. |
| IV. Performance Requirements | PASS | Scheduler and batch budgets are defined and benchmarked. Due-schedule and batch-item queries are indexed; catch-up is bounded; batch concurrency is bounded; no unbounded in-memory collections. |
| Quality Gates | PASS | Existing lint, type, test, coverage, secret-scan, and Conventional Commits gates apply unchanged. |
| Development Workflow | PASS | Spec-first workflow, Constitution Check in the plan, tasks phase next, PR review, and human merge. |
| Complexity | PASS | No constitution violations. The scheduler lease, batch executor, and recurrence calculator are necessary for unattended multi-repository operation and are justified in research. Complexity Tracking is intentionally empty. |

**Gate result**: PASS. No violations require justification.

**Post-design re-check (Phase 1)**: PASS. The design keeps one active run per repository, preserves
the Draft-PR/human-merge gate, isolates repository failures, and adds only explicitly bounded
scheduler and batch-execution complexity.

## Project Structure

### Documentation (this feature)

```text
specs/002-scheduled-multi-repo-runs/
├── plan.md              # This file (/speckit.plan command output)
├── research.md          # Phase 0 output (/speckit.plan command)
├── data-model.md        # Phase 1 output (/speckit.plan command)
├── quickstart.md        # Phase 1 output (/speckit.plan command)
├── contracts/
│   ├── cli-scheduling.md
│   ├── scheduler.md
│   ├── batch-execution.md
│   └── schedule-recurrence.md
└── tasks.md             # Phase 2 output (/speckit.tasks command - NOT created here)
```

### Source Code (repository root)

```text
src/scm_agent/
├── domain/
│   ├── scheduling.py          # Schedule, group, batch, item models and enums
│   ├── recurrence.py          # Timezone-aware next-occurrence calculator
│   ├── state_machine.py       # Existing run state machine
│   └── ...                    # Existing domain modules
├── services/
│   ├── group_service.py       # Repository-group CRUD and validation
│   ├── schedule_service.py    # Schedule CRUD, pause/resume/delete, next occurrence
│   ├── scheduler_service.py   # Due-schedule selection, idempotent batch creation
│   ├── batch_service.py       # Batch/item queries, cancellation, summaries
│   ├── batch_executor.py      # Bounded execution of batch items through RunService
│   ├── run_service.py         # Refactored to expose create_run + execute_run
│   └── ...                    # Existing services
├── adapters/persistence/
│   ├── models.py              # Existing tables plus scheduling tables
│   ├── repositories.py        # Existing store plus scheduling repositories
│   └── db.py                  # Engine, PRAGMAs, scheduler lease helpers
├── cli/commands/
│   ├── group.py               # group create/list/show/update/delete
│   ├── schedule.py            # schedule create/list/show/pause/resume/delete/run-now
│   ├── batch.py               # batch list/show/cancel
│   ├── scheduler.py           # scheduler run and scheduler tick
│   └── ...                    # Existing commands
├── workers/
│   └── scheduler_loop.py      # Poll/lease loop around scheduler tick
└── ...

migrations/versions/
└── 0002_scheduled_runs.py

tests/
├── unit/domain/test_recurrence.py
├── unit/services/test_scheduler_service.py
├── unit/services/test_batch_executor.py
├── unit/services/test_batch_service.py
├── integration/test_scheduling_sqlite.py
├── contract/test_cli_scheduling.py
└── e2e/test_scheduled_batch.py
```

**Structure Decision**: Keep the existing single-project, ports-and-adapters layout. Scheduling
state is persisted in SQLite, recurrence is isolated in `domain/recurrence.py`, and batch
execution wraps the existing `RunService` rather than duplicating the maintenance workflow. The
scheduler loop is a thin worker around an idempotent `SchedulerService.tick()` so it can be tested
deterministically and also invoked by an external cron-style trigger.

## Complexity Tracking

No violations. The Constitution Check passes without exceptions, so no complexity entries are
recorded.
