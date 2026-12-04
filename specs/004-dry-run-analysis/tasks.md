# Tasks: Dry-Run Analysis Mode

**Input**: Design documents from `/specs/004-dry-run-analysis/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`

**Tests**: Required. The constitution mandates automated tests for every behavior change, and the plan defines unit, integration, end-to-end, and security coverage. Test tasks are written first and must fail before implementation.

**Organization**: Tasks are grouped by user story so each story remains independently implementable and testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Maps to the user story in `spec.md` (`US1`–`US4`)
- Every task includes an exact file path

## Path Conventions

Single Python project: `src/scm_agent/` and `tests/` at repository root.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Add deterministic fixtures and test skeletons for dry-run work.

- [ ] T001 Create `tests/fixtures/dry_run.py` with local repository builders and fake host/sandbox helpers for eligible, no-candidate, failing-check, and guardrail-blocked dry-runs
- [ ] T002 [P] Create fixture repositories under `tests/fixtures/dry_run/` for `eligible/`, `no_candidate/`, `failing_checks/`, and `guardrail_blocked/`, each with a manifest and check command
- [ ] T003 [P] Create test module files `tests/unit/services/test_dry_run_service.py`, `tests/integration/test_dry_run_parity.py`, `tests/integration/test_dry_run_batch.py`, `tests/e2e/test_dry_run_flow.py`, and `tests/security/test_dry_run_redaction.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Mode, persistence, state, guard, and workspace primitives shared by every story.

**⚠️ CRITICAL**: Complete Phase 1 and Phase 2 before starting any user story.

- [ ] T004 Add `RunMode` (`real`, `dry_run`) and `DryRunOutcome` (`analysis_completed`, `no_candidate`, `validation_failed`, `guardrail_blocked`, `unsupported_repository`, `execution_error`, `interrupted`) to `src/scm_agent/domain/enums.py`
- [ ] T005 Add `mode: RunMode = RunMode.REAL` and `analysis_outcome: DryRunOutcome | None = None` to `MaintenanceRun` in `src/scm_agent/domain/models.py`; real runs MUST keep `analysis_outcome IS NULL`, and a completed dry-run MUST have a non-null `analysis_outcome`
- [ ] T006 Create `src/scm_agent/domain/dry_run.py` with `DeliveryPreview` (title, body, proposed branch, base branch, `is_preview=True`) and `DryRunReport` (run ID, outcome, duration seconds `>= 0`, delivery preview, redacted report JSON, created_at)
- [ ] T007 [P] Add `runs.mode` (not null, default `'real'`, `CHECK (mode IN ('real','dry_run'))`) and `runs.analysis_outcome` (nullable, `CHECK (analysis_outcome IS NULL OR analysis_outcome IN ('analysis_completed','no_candidate','validation_failed','guardrail_blocked','unsupported_repository','execution_error','interrupted'))`) plus the `dry_run_reports` row (`run_id` unique FK with cascade, `duration_seconds >= 0`, one report per run) to `src/scm_agent/adapters/persistence/models.py`
- [ ] T008 [P] Add `mode` to `ScheduleRow` and `ScheduledBatchRow` (`CHECK (mode IN ('real','dry_run'))`) and `analyzed_count`, `no_candidate_count`, `guardrail_blocked_count` counters (`>= 0`) to `src/scm_agent/adapters/persistence/models.py`
- [ ] T009 Create `migrations/versions/0004_dry_run_mode.py` with revision `0004_dry_run_mode` and `down_revision = "0003_lockfile_dependencies"`; add the run, schedule, and batch columns, create `dry_run_reports`, and reverse all changes in `downgrade()`
- [ ] T010 Create `src/scm_agent/adapters/persistence/dry_run_store.py` with `add_report`, `get_report`, and run-mode/outcome helpers; enforce one report per run and cascade with the run
- [ ] T011 Add `dry_run.completed` transitions to `src/scm_agent/domain/state_machine.py` from `ANALYZING`, `CHANGE_PREPARED`, and `VALIDATING` to `COMPLETED`; real-run transitions remain unchanged
- [ ] T012 Add `DryRunViolationError` with code `dry_run_violation` to `src/scm_agent/domain/errors.py`
- [ ] T013 Create `src/scm_agent/adapters/github/dry_run.py` with a `RemoteWriteGuard` proxy that allows `verify_access`, `recent_commits`, `get_pull_request`, and `list_reviews` and raises `DryRunViolationError` on `ensure_fork`, `sync_fork`, `create_draft_pull_request`, `update_pull_request_body`, and `delete_branch`
- [ ] T014 Add `read_only: bool = False` to `GitWorkspace` in `src/scm_agent/adapters/sandbox/workspace.py`; read-only mode raises `DryRunViolationError` on `create_branch`, `commit`, `push`, `add_remote`, and `set_remote`
- [ ] T015 Extract `redact` and `sanitize_source` into `src/scm_agent/domain/redaction.py` and re-export them from `src/scm_agent/analyzers/lockfiles/redaction.py`
- [ ] T016 Wire `DryRunStore` and the dry-run guard into `src/scm_agent/cli/context.py` and extend `RunService.__init__` in `src/scm_agent/services/run_service.py` with optional dry-run store and guard dependencies
- [ ] T017 Add unit tests for `RunMode`/`DryRunOutcome` serialization, the state transitions, `RemoteWriteGuard`, read-only `GitWorkspace`, and report persistence in `tests/unit/domain/test_state_machine.py`, `tests/unit/adapters/test_dry_run_host.py`, and `tests/unit/adapters/test_workspace.py`

**Checkpoint**: Foundation ready — mode, persistence, state, guard, and workspace primitives exist for every story.

---

## Phase 3: User Story 1 - Analyze a Repository Without Creating a Pull Request (Priority: P1) 🎯 MVP

**Goal**: Start a manual dry-run that performs analysis, selection, change generation, guardrails, and validation, then ends with a report and zero remote writes.

**Independent Test**: Run a dry-run on `tests/fixtures/dry_run/eligible/` with read-only credentials; confirm a report exists, validation ran, and there is no branch, commit, push, fork, or Draft PR.

### Tests for User Story 1 (write first, confirm they fail)

- [ ] T018 [P] [US1] Unit-test `RunService.create_run`/`start` mode persistence and validation in `tests/unit/services/test_dry_run_service.py`
- [ ] T019 [P] [US1] Unit-test dry-run state transitions for no-candidate, guardrail-blocked, passed, and failed outcomes in `tests/unit/domain/test_state_machine.py`
- [ ] T020 [P] [US1] Unit-test every allowed and blocked `RemoteWriteGuard` method in `tests/unit/adapters/test_dry_run_host.py`
- [ ] T021 [P] [US1] Unit-test read-only `GitWorkspace` branch, commit, push, and remote guards in `tests/unit/adapters/test_workspace.py`
- [ ] T022 [P] [US1] Integration-test a manual dry-run with read-only credentials in `tests/integration/test_dry_run_parity.py`

### Implementation for User Story 1

- [ ] T023 [US1] Add `mode` to `RunService.create_run`, `start`, and `execute_run` in `src/scm_agent/services/run_service.py`, defaulting to `RunMode.REAL` and carrying it through graph state
- [ ] T024 [US1] Update `stage_validate_access` in `src/scm_agent/services/run_service.py` to skip `ensure_fork` and `sync_fork` for dry-runs and audit `fork_created: false` / `fork_synced: false`
- [ ] T025 [US1] Update `stage_prepare_workspace` in `src/scm_agent/services/run_service.py` to create a read-only dry-run workspace without a branch or fork remote, while recording the proposed branch name in the change set
- [ ] T026 [US1] Add the `dry_run_report` terminal stage to `src/scm_agent/services/run_service.py`: build the preview/report, persist it, clean the workspace, set `analysis_outcome`, and transition with `dry_run.completed`
- [ ] T027 [US1] Update routing in `src/scm_agent/agent/graph.py` so dry-run no-candidate, guardrail-blocked, and validation-failed outcomes reach `dry_run_report` instead of `abandon`/`fail`
- [ ] T028 [US1] Add defense-in-depth to `stage_create_draft_pr` in `src/scm_agent/services/run_service.py` to raise `DryRunViolationError` if a dry-run ever reaches it
- [ ] T029 [US1] Map dry-run failures in `src/scm_agent/services/run_service.py` to `analysis_outcome` values (`unsupported_repository`, `execution_error`, `validation_failed`) while retaining the report
- [ ] T030 [US1] Add `--mode {real,dry_run}` and the `--dry-run` alias to `src/scm_agent/cli/commands/run.py`, and include mode and analysis outcome in `run status` and `run list` output

**Checkpoint**: User Story 1 is fully functional and independently testable on the eligible and no-candidate fixtures.

---

## Phase 4: User Story 2 - Preview the Proposed Change and Its Evidence (Priority: P2)

**Goal**: Produce a complete, redacted, clearly labelled dry-run report with the proposed diff, files, risk, validation, guardrails, duration, and Draft PR body preview.

**Independent Test**: Complete a dry-run and confirm `run report` contains the diff, changed files, risk, rationale, validation, guardrails, duration, and a preview labelled dry-run with no live PR URL.

### Tests for User Story 2 (write first, confirm they fail)

- [ ] T031 [P] [US2] Unit-test `DryRunService` preview construction, labeling, and absence of a PR URL in `tests/unit/services/test_dry_run_service.py`
- [ ] T032 [P] [US2] Unit-test dry-run `ReportService.build` and `render_markdown` fields in `tests/unit/services/test_report_service.py`
- [ ] T033 [P] [US2] Contract-test every required report and preview field from `contracts/dry-run-report.md` in `tests/contract/test_cli_run.py`
- [ ] T034 [P] [US2] End-to-end-test the dry-run report and preview in `tests/e2e/test_dry_run_flow.py`

### Implementation for User Story 2

- [ ] T035 [US2] Create `src/scm_agent/services/dry_run_service.py` with a preview builder that reuses the Draft PR body structure and adds the dry-run banner and human-action guidance
- [ ] T036 [US2] Persist the `DryRunReport` through `src/scm_agent/adapters/persistence/dry_run_store.py` and write redacted `dry-run-report.md` and `dry-run-diff.txt` artifacts through `src/scm_agent/services/run_service.py`
- [ ] T037 [US2] Extend `src/scm_agent/services/report_service.py::build` and `render_markdown` to include mode, analysis outcome, duration, delivery preview, and `delivery: null`
- [ ] T038 [US2] Apply `src/scm_agent/domain/redaction.py` to the proposed diff, preview, validation logs, and report JSON before persistence
- [ ] T039 [US2] Store candidate, validation, guardrail, lockfile, and duration summaries in the report row in `src/scm_agent/services/dry_run_service.py`
- [ ] T040 [US2] Ensure the dry-run terminal stage always cleans the workspace and sandbox in `src/scm_agent/services/run_service.py`, including failure paths, and records cleanup audit details
- [ ] T041 [US2] Update `src/scm_agent/cli/commands/run.py` report output to label dry-runs and suppress live PR links or delivered status
- [ ] T042 [US2] Emit `dry_run.previewed` and `dry_run.completed` audit events with `remote_side_effects: false`, outcome, duration, and report artifact path in `src/scm_agent/services/run_service.py`

**Checkpoint**: Reviewers can decide whether to run for real from the dry-run report alone.

---

## Phase 5: User Story 3 - Dry-Run Scheduled and Multi-Repository Work (Priority: P3)

**Goal**: Run analysis-only schedules and batches with per-repository reports, isolated failures, and dry-run summary counters.

**Independent Test**: Run a dry-run batch over three repositories including one failing repository; confirm three reports, isolated failure, dry-run counters, and zero Draft PRs.

### Tests for User Story 3 (write first, confirm they fail)

- [ ] T043 [P] [US3] Unit-test `Schedule` and `ScheduledBatch` mode validation and defaults in `tests/unit/domain/test_recurrence.py` or `tests/unit/domain/test_batch_state.py`
- [ ] T044 [P] [US3] Unit-test scheduler and manual-batch mode propagation in `tests/unit/services/test_scheduler_service.py`
- [ ] T045 [P] [US3] Integration-test a multi-repository dry-run batch with one failure in `tests/integration/test_dry_run_batch.py`
- [ ] T046 [P] [US3] Integration-test a scheduled dry-run occurrence advancing `next_run_at` with no real run in `tests/integration/test_schedule_single_repo.py`

### Implementation for User Story 3

- [ ] T047 [US3] Add `mode: RunMode = RunMode.REAL` to `Schedule` and `ScheduledBatch` in `src/scm_agent/domain/scheduling.py`, propagate it in `new_schedule`, and validate enum values
- [ ] T048 [US3] Add `mode` to `ScheduleService` creation/update paths in `src/scm_agent/services/schedule_service.py` and `--mode {real,dry_run}` / `--dry-run` to `src/scm_agent/cli/commands/schedule.py`
- [ ] T049 [US3] Propagate the schedule mode to manual and scheduled batches in `src/scm_agent/services/scheduler_service.py` and `src/scm_agent/services/batch_service.py`
- [ ] T050 [US3] Pass `mode` from `ScheduledBatch` to `RunService.create_run` in `src/scm_agent/services/batch_executor.py` and map dry-run outcomes to `succeeded`, `skipped`, or `failed` with reason codes
- [ ] T051 [US3] Populate `analyzed_count`, `no_candidate_count`, and `guardrail_blocked_count` in `src/scm_agent/services/batch_service.py` and expose `draft_prs_created: 0` for dry-run batches
- [ ] T052 [US3] Update `batch list`/`batch show` and JSON output in `src/scm_agent/cli/commands/batch.py` with mode and dry-run counters
- [ ] T053 [US3] Persist schedule/batch mode and counters in `src/scm_agent/adapters/persistence/scheduling_store.py` and verify the migration round-trips in `tests/unit/adapters/test_scheduling_store.py`

**Checkpoint**: Dry-run is available for manual, scheduled, and multi-repository work.

---

## Phase 6: User Story 4 - Preserve Safety and Behavioral Parity (Priority: P4)

**Goal**: Prove dry-run cannot deliver, uses the same analysis/guardrails/validation as real mode, cleans up fully, and never leaks secrets.

**Independent Test**: Run the same fixture in dry-run and real mode with write-capable credentials; confirm identical candidate/diff/guardrails/validation, zero dry-run writes, full cleanup, and redacted reports.

### Tests for User Story 4 (write first, confirm they fail)

- [ ] T054 [P] [US4] Contract-test that write-capable credentials still produce zero fork/push/PR/review/merge actions in `tests/integration/test_dry_run_parity.py`
- [ ] T055 [P] [US4] Integration-test dry-run/real parity for candidate, diff, guardrails, and validation in `tests/integration/test_dry_run_parity.py`
- [ ] T056 [P] [US4] Security-test that tokens, credentials, and private source URLs never reach reports, logs, or artifacts in `tests/security/test_dry_run_redaction.py`
- [ ] T057 [P] [US4] Integration-test secret and protected-path guardrail blocking in dry-run in `tests/integration/test_dry_run_parity.py`
- [ ] T058 [P] [US4] Integration-test cancellation, interruption, and stale recovery cleanup in `tests/integration/test_run_failures.py`

### Implementation for User Story 4

- [ ] T059 [US4] Wrap the configured `RepositoryHost` in `RemoteWriteGuard` for dry-runs in `src/scm_agent/cli/context.py` and `src/scm_agent/services/run_service.py`
- [ ] T060 [US4] Enforce read-only `GitWorkspace` for dry-runs in `src/scm_agent/services/run_service.py` and keep the `stage_create_draft_pr` guard active
- [ ] T061 [US4] Verify lockfile-aware dry-runs use the existing detection, apply, guardrail, and validation path in `src/scm_agent/services/run_service.py` and `src/scm_agent/services/dependency_service.py`
- [ ] T062 [US4] Extend `src/scm_agent/services/recovery_service.py` to record `dry_run.interrupted` and `analysis_outcome = interrupted`, and to clean dry-run workspaces for stale runs
- [ ] T063 [US4] Record `dry_run.violation` and set `analysis_outcome = execution_error` when a guard raises in `src/scm_agent/services/run_service.py`
- [ ] T064 [US4] Ensure dry-run completion never sets `RunOutcome`, never authorizes delivery, and never marks a PR ready; add a regression assertion in `tests/integration/test_dry_run_parity.py`
- [ ] T065 [US4] Add a no-side-effects regression test asserting no `pull_requests` row, no branch/commit/push, no fork, and an unchanged upstream SHA in `tests/integration/test_dry_run_parity.py`
- [ ] T066 [US4] Apply redaction and secret scanning to every retained report/artifact path in `src/scm_agent/services/dry_run_service.py` and verify with `tests/security/test_dry_run_redaction.py`

**Checkpoint**: All four user stories work independently, and dry-run safety is proven by tests.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Documentation, performance, and full-gate validation.

- [ ] T067 [P] Add `docs/dry-run.md` and update `README.md` with dry-run usage, safety guarantees, report fields, and limitations
- [ ] T068 [P] Update `docs/scheduling.md` with dry-run schedule/batch behavior and counters
- [ ] T069 [P] Add `tests/performance/test_dry_run_report.py` benchmarking report generation (<2 s after validation) and batch overhead
- [ ] T070 Run quickstart scenarios 1–13 from `specs/004-dry-run-analysis/quickstart.md` against the fixtures and record results
- [ ] T071 Run the full quality gates: `uv run pytest`, coverage ≥80%, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, and the secret scan
- [ ] T072 Refactor duplicated preview/report-body logic between `src/scm_agent/services/run_service.py` and `src/scm_agent/services/dry_run_service.py`
- [ ] T073 Update `docs/runbook.md` with dry-run operation, cleanup, and troubleshooting guidance

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately.
- **Foundational (Phase 2)**: Depends on Phase 1 — blocks every user story.
- **User Stories (Phases 3–6)**: All depend on Phase 2.
  - US1 establishes mode plumbing, the dry-run stage, and CLI mode.
  - US2 depends on US1 because it renders the persisted report and preview.
  - US3 depends on US1 and the batch/schedule mode plumbing; it can start after US1.
  - US4 depends on US1–US3 because it verifies parity and cleanup across all paths.
- **Polish (Phase 7)**: Depends on all desired stories being complete.

### User Story Dependencies

- **US1 (P1)**: Starts after Foundational; no dependency on other stories.
- **US2 (P2)**: Starts after US1; independently testable on the eligible fixture.
- **US3 (P3)**: Starts after US1; independently testable with the batch fixture.
- **US4 (P4)**: Starts after US1–US3; independently testable with parity and security fixtures.

### Within Each User Story

- Tests are written first and must fail.
- Models and persistence precede services.
- Services precede CLI and graph integration.
- Core implementation precedes end-to-end validation.
- Complete one story before moving to the next priority.

---

## Parallel Execution Examples

### Setup

```text
Task: T001 Create dry-run fixture helpers in tests/fixtures/dry_run.py
Task: T002 Create dry-run fixture repositories
Task: T003 Create dry-run test module skeletons
```

### Foundational

```text
Task: T007 Add runs and dry_run_reports persistence
Task: T008 Add schedule and batch mode columns
Task: T013 Implement RemoteWriteGuard
Task: T014 Implement read-only GitWorkspace
Task: T015 Extract shared redaction helpers
```

### User Story 1 tests

```text
Task: T018 Unit-test mode persistence
Task: T019 Unit-test dry-run transitions
Task: T020 Unit-test RemoteWriteGuard
Task: T021 Unit-test read-only workspace
Task: T022 Integration-test manual dry-run
```

### User Stories 2 and 3 after US1

```text
Task: T035 Build the delivery preview
Task: T037 Extend ReportService
Task: T047 Add schedule/batch mode
Task: T050 Map dry-run batch outcomes
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational.
3. Complete Phase 3: User Story 1 (`T018`–`T030`).
4. **STOP and validate**: run a manual dry-run and confirm zero remote writes.
5. Demo the report and no-side-effects evidence.

### Incremental Delivery

1. Setup + Foundational → mode, persistence, and guards ready.
2. US1 → manual dry-run with no delivery (MVP).
3. US2 → full report and delivery preview.
4. US3 → scheduled and multi-repository dry-runs.
5. US4 → parity, safety, cleanup, and redaction proof.
6. Polish → docs, performance, and full gates.

### Parallel Team Strategy

1. Team completes Setup and Foundational together.
2. Developer A: US1 manual dry-run.
3. Developer B: US2 report and preview after US1's persistence lands.
4. Developer C: US3 schedule/batch plumbing after US1 mode is stable.
5. Developer D: US4 parity and safety tests after US1–US3.
6. Team completes Polish together.

---

## Notes

- `[P]` tasks touch different files and can run in parallel.
- `[Story]` labels map work to the acceptance scenarios in `spec.md`.
- Every task has an exact file path and is executable without extra context.
- Tests are mandatory under Constitution Principle II and must fail before implementation.
- Commit after each task or logical group using Conventional Commits.
- Stop at each checkpoint to validate the story independently.
