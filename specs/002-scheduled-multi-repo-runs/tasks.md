# Tasks: Scheduled Multi-Repository Runs

**Input**: Design documents from `/specs/002-scheduled-multi-repo-runs/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/, quickstart.md

**Tests**: Required by the project constitution (Testing Standards), even though the template
marks them optional. Test tasks MUST be written first and MUST fail before implementation.

**Organization**: Tasks are grouped by user story to enable independent implementation and
testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3, US4)
- Every task includes an exact file path

## Path Conventions

Single project at the repository root: `src/scm_agent/`, `tests/`, `migrations/`, `docs/`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Add the scheduling module/test scaffolding and configuration surface.

- [X] T001 Create scheduling module and test directories: `src/scm_agent/domain/`, `src/scm_agent/services/`, `src/scm_agent/cli/commands/`, `src/scm_agent/workers/`, `tests/unit/domain/`, `tests/unit/services/`, `tests/unit/adapters/`, `tests/integration/`, `tests/contract/`, `tests/e2e/`, and `tests/performance/`.
- [X] T002 Add scheduler settings to `src/scm_agent/config.py`: `scheduler_poll_seconds` (default 30), `scheduler_lease_ttl_seconds`, `schedule_grace_seconds` (default 3600), `scheduler_catchup_limit` (default 24), `max_repositories_per_batch` (default 50), and `batch_time_budget_seconds`; add matching keys to `.env.example`.
- [X] T003 [P] Add scheduling test fixtures in `tests/fixtures/scheduling.py`: fake clock, fake run executor, in-memory store helper, and deterministic batch/schedule builders.
- [X] T004 [P] Add test skeletons in `tests/unit/domain/test_recurrence.py`, `tests/unit/domain/test_batch_state.py`, `tests/unit/services/test_scheduler_service.py`, `tests/unit/services/test_batch_executor.py`, `tests/integration/test_scheduling_sqlite.py`, `tests/contract/test_cli_scheduling.py`, and `tests/e2e/test_scheduled_batch.py`.
- [X] T005 [P] Register new CLI command groups in `src/scm_agent/cli/app.py` and create placeholder modules `src/scm_agent/cli/commands/group.py`, `schedule.py`, `batch.py`, and `scheduler.py`.
- [X] T006 [P] Add a `scheduler` pytest marker to `pyproject.toml` and include it in the test configuration.
- [X] T007 [P] Add `tests/performance/test_scheduler_latency.py` and `tests/performance/test_batch_startup.py` skeletons for scheduler and batch budgets.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core scheduling domain, persistence, orchestration, and run integration that MUST be
complete before any user story can be implemented.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T008 Implement scheduling enums in `src/scm_agent/domain/scheduling.py`: `ScheduleState` (`paused`, `enabled`, `deleted`), `RecurrenceType` (`daily`, `weekly`, `custom`), `ScopeType` (`repository`, `group`), `BatchStatus` (`queued`, `running`, `completed`, `partial`, `failed`, `cancelled`, `skipped`), `BatchItemStatus` (`queued`, `running`, `awaiting_human`, `succeeded`, `failed`, `skipped`, `cancelled`, `deferred`), `BatchTrigger` (`scheduled`, `manual`), and common reason codes.
- [X] T009 Implement domain models in `src/scm_agent/domain/scheduling.py` for RepositoryGroup, GroupMember, Schedule, ScheduledBatch, BatchItem, AutomationAuditEvent, and SchedulerLease, including non-negative counts, schedule scope validation, and terminal-state rules.
- [X] T010 Implement the timezone-aware recurrence calculator in `src/scm_agent/domain/recurrence.py` for daily, weekly, and custom intervals, with the DST rules from `contracts/schedule-recurrence.md`; add tests in `tests/unit/domain/test_recurrence.py`.
- [X] T011 Implement batch and item state transitions in `src/scm_agent/domain/batch_state.py` using the transition tables in `data-model.md`; add tests in `tests/unit/domain/test_batch_state.py`.
- [X] T012 Add ORM models in `src/scm_agent/adapters/persistence/models.py` for `repository_groups`, `repository_group_members`, `schedules`, `scheduled_batches`, `batch_items`, `automation_audit_events`, and `scheduler_leases`, including `UNIQUE (name)`, exactly-one-scope check, custom `interval_minutes >= 60`, daily/weekly `time_of_day` check, weekly `weekday BETWEEN 0 AND 6`, `state IN ('paused','enabled','deleted')`, `state <> 'enabled' OR next_run_at IS NOT NULL`, partial unique occurrence index `(schedule_id, occurrence_at) WHERE trigger='scheduled'`, `UNIQUE (batch_id, repository_id)`, non-negative batch counts, item status check, and `expires_at > heartbeat_at` on the lease.
- [X] T013 Create Alembic migration `migrations/versions/0002_scheduled_runs.py` with every table, foreign key, CHECK constraint, unique constraint, and index from `data-model.md`; verify upgrade and downgrade on a temporary database.
- [X] T014 Extend `src/scm_agent/adapters/persistence/repositories.py` with group, schedule, batch, item, automation-audit, and scheduler-lease persistence; add tests in `tests/unit/adapters/test_scheduling_repository.py`.
- [X] T015 Implement scheduler lease acquire/renew/release helpers in `src/scm_agent/services/scheduler_lease.py` using `BEGIN IMMEDIATE`; add tests in `tests/unit/services/test_scheduler_lease.py`.
- [X] T016 Implement automation audit recording in `src/scm_agent/services/automation_audit_service.py` with redaction; add tests in `tests/unit/services/test_automation_audit_service.py`.
- [X] T017 Refactor `src/scm_agent/services/run_service.py` to expose `create_run` and `execute_run` while preserving `start`; update `src/scm_agent/cli/commands/run.py` and existing tests; add `tests/unit/services/test_run_service_split.py`.
- [X] T018 Define the `GroupService` interface, membership validation helpers, and test doubles in `src/scm_agent/services/group_service.py`; add scaffolding tests in `tests/unit/services/test_group_service.py`. Full CRUD behavior is implemented in US2.
- [X] T019 Define the `ScheduleService` interface, persistence ports, and next-run hook in `src/scm_agent/services/schedule_service.py`; add scaffolding tests in `tests/unit/services/test_schedule_service.py`. Repository scope is implemented in US1; group scope and control in US2/US3.
- [X] T020 Define the `SchedulerService.tick` interface, due-query port, and fake-clock harness in `src/scm_agent/services/scheduler_service.py`; add scaffolding tests in `tests/unit/services/test_scheduler_service.py`. Single-repository behavior is implemented in US1; group/overlap/catch-up behavior in US2/US4.
- [X] T021 Define the `BatchService` interface, count-update helpers, and item query ports in `src/scm_agent/services/batch_service.py`; add scaffolding tests in `tests/unit/services/test_batch_service.py`. Story-specific behavior is implemented in US1–US3.
- [X] T022 Define the `BatchExecutor` interface, injected `RunService` port, and thread-pool harness in `src/scm_agent/services/batch_executor.py`; add scaffolding tests in `tests/unit/services/test_batch_executor.py`. Single-item and multi-item behavior is implemented in US1/US2.
- [X] T023 Wire new services and stores into `src/scm_agent/cli/context.py`; add context tests in `tests/unit/test_context.py`.
- [X] T024 Wire the group command group and shared output/exit-code scaffolding in `src/scm_agent/cli/commands/group.py`; add contract stubs in `tests/contract/test_cli_group.py`. Command behavior is implemented in US2/US3.
- [X] T025 Wire the schedule command group and shared output/exit-code scaffolding in `src/scm_agent/cli/commands/schedule.py`; add contract stubs in `tests/contract/test_cli_schedule.py`. Command behavior is implemented in US1/US3.
- [X] T026 Wire the batch command group and shared output/exit-code scaffolding in `src/scm_agent/cli/commands/batch.py`; add contract stubs in `tests/contract/test_cli_batch.py`. Command behavior is implemented in US1/US3.
- [X] T027 Wire the scheduler command group and shared output/exit-code scaffolding in `src/scm_agent/cli/commands/scheduler.py`; add contract stubs in `tests/contract/test_cli_scheduler.py`. Command behavior is implemented in US3.
- [X] T028 Add validation for invalid scope, recurrence, timezone, and duplicate membership in `src/scm_agent/domain/scheduling.py` and `src/scm_agent/services/schedule_service.py`; add tests in `tests/unit/services/test_schedule_validation.py`.
- [X] T029 Add config validation tests for the new scheduler settings in `tests/unit/test_config.py`.
- [X] T030 Update existing run/CLI tests affected by the `RunService` split in `tests/unit/services/test_run_service.py` and `tests/contract/test_cli_run.py`.

**Checkpoint**: Foundation ready — user story implementation can now begin.

---

## Phase 3: User Story 1 - Schedule Recurring Maintenance for a Repository (Priority: P1) 🎯 MVP

**Goal**: A maintainer can create, enable, pause, and observe a recurring schedule for one
registered repository. Due occurrences create a batch, execute one run, and stop at a Draft PR.

**Independent Test**: Create a schedule due shortly for one fixture repository, tick the scheduler,
execute the batch, and confirm a Draft PR is created while the upstream default branch is
unchanged; pause the schedule and confirm the next occurrence is skipped.

### Tests for User Story 1

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation.**

- [X] T031 [P] [US1] Contract test for `schedule create/list/show/enable/pause` in `tests/contract/test_cli_schedule_us1.py`.
- [X] T032 [P] [US1] Integration test for a due single-repository schedule through tick, batch execution, and fake Draft PR creation in `tests/integration/test_schedule_single_repo.py`.
- [X] T033 [P] [US1] Unit test for schedule lifecycle and repository-scope validation in `tests/unit/services/test_schedule_service_us1.py`.

### Implementation for User Story 1

- [X] T034 [US1] Implement repository-scope schedule creation, enable, pause, and next-run computation in `src/scm_agent/services/schedule_service.py`.
- [X] T035 [US1] Implement single-repository due-schedule handling in `src/scm_agent/services/scheduler_service.py`, including one batch and one item and idempotent occurrence creation.
- [X] T036 [US1] Implement single-item execution and run-status mapping in `src/scm_agent/services/batch_executor.py`.
- [X] T037 [US1] Implement `schedule create`, `list`, `show`, `enable`, and `pause` in `src/scm_agent/cli/commands/schedule.py`.
- [X] T038 [US1] Implement `batch run` for a queued batch in `src/scm_agent/cli/commands/batch.py`.
- [X] T039 [US1] Emit automation audit events for schedule, batch, and item transitions in `src/scm_agent/services/automation_audit_service.py`.
- [X] T040 [US1] Implement the repository eligibility pre-check for active run, open Draft PR, and awaiting-human states in `src/scm_agent/services/batch_executor.py`.
- [X] T041 [US1] Implement pause semantics so paused schedules are never due in `src/scm_agent/services/schedule_service.py` and `src/scm_agent/services/scheduler_service.py`.
- [X] T042 [US1] Add idempotency coverage for repeated ticks of the same occurrence in `tests/integration/test_scheduler_idempotency.py`.
- [X] T043 [US1] Add end-to-end single-repository scheduled Draft PR coverage in `tests/e2e/test_scheduled_single_repo.py`.
- [X] T044 [US1] Add schedule validation tests for scope, custom interval, daily/weekly time, and timezone in `tests/unit/services/test_schedule_validation.py`.
- [X] T045 [US1] Add audit completeness tests for schedule lifecycle and item outcomes in `tests/unit/services/test_automation_audit_us1.py`.
- [X] T046 [US1] Implement human and JSON output for next-occurrence and last-outcome fields in `src/scm_agent/cli/commands/schedule.py`.
- [X] T047 [US1] Add batch item status mapping tests for awaiting-human, succeeded, failed, and skipped in `tests/unit/services/test_batch_executor_us1.py`.
- [X] T048 [US1] Map no-candidate and abandoned runs to skipped items with reasons in `src/scm_agent/services/batch_executor.py`.
- [X] T049 [US1] Add CLI exit-code tests for schedule and batch commands in `tests/contract/test_cli_scheduling_exit_codes.py`.
- [X] T050 [US1] Validate the MVP checkpoint with `tests/integration/test_schedule_single_repo.py` and the quickstart steps in `quickstart.md`.

**Checkpoint**: User Story 1 is fully functional and independently testable as the MVP.

---

## Phase 4: User Story 2 - Run One Schedule Across Multiple Repositories (Priority: P2)

**Goal**: A schedule can target an explicit repository group. The batch creates one independent
run per eligible repository, isolates failures, de-duplicates repositories, and respects
concurrency.

**Independent Test**: Schedule a group of three repositories where one is ineligible or failing;
confirm the other two create independent Draft PRs, the third records an actionable skip/failure,
and no upstream branch changes.

### Tests for User Story 2

- [X] T051 [P] [US2] Contract tests for group create/list/show/update/delete in `tests/contract/test_cli_group.py`.
- [X] T052 [P] [US2] Integration test for a multi-repository batch with one ineligible or failing repository in `tests/integration/test_multi_repo_batch.py`.
- [X] T053 [P] [US2] Unit tests for eligibility, duplicate-repository de-duplication, and failure isolation in `tests/unit/services/test_batch_eligibility.py`.

### Implementation for User Story 2

- [X] T054 [US2] Implement group CRUD and membership validation in `src/scm_agent/services/group_service.py`.
- [X] T055 [US2] Implement group CLI commands in `src/scm_agent/cli/commands/group.py`.
- [X] T056 [US2] Add group scope to schedule creation and validation in `src/scm_agent/services/schedule_service.py`.
- [X] T057 [US2] Expand group scope into unique repository items in `src/scm_agent/services/scheduler_service.py`.
- [X] T058 [US2] Implement multi-item concurrent execution with `ThreadPoolExecutor` in `src/scm_agent/services/batch_executor.py`.
- [X] T059 [US2] Implement per-repository eligibility checks for active runs, open Draft PRs, awaiting-human runs, and inactive repositories in `src/scm_agent/services/batch_executor.py`.
- [X] T060 [US2] Implement failure isolation and item status mapping in `src/scm_agent/services/batch_executor.py`.
- [X] T061 [US2] Implement batch counts and completion statuses in `src/scm_agent/services/batch_service.py`.
- [X] T062 [US2] Record an empty group as a skipped batch with reason `empty_group` in `src/scm_agent/services/scheduler_service.py`.
- [X] T063 [US2] Ensure group edits affect future batches only in `src/scm_agent/services/group_service.py`.
- [X] T064 [US2] Extend `batch run` to process all queued items in `src/scm_agent/cli/commands/batch.py`.
- [X] T065 [US2] Add concurrency and queued/deferred status tests in `tests/integration/test_batch_concurrency.py`.
- [X] T066 [US2] Add unsupported and inaccessible repository tests in `tests/integration/test_batch_unsupported.py`.
- [X] T067 [US2] Emit group and batch-item audit events in `src/scm_agent/services/automation_audit_service.py`.
- [X] T068 [US2] Add end-to-end multi-repository scheduled batch coverage in `tests/e2e/test_scheduled_multi_repo.py`.
- [X] T069 [US2] Add duplicate repository de-duplication tests in `tests/unit/services/test_batch_dedupe.py`.
- [X] T070 [US2] Refuse group deletion while schedules reference it in `src/scm_agent/services/group_service.py`.
- [X] T071 [US2] Add group member validation tests in `tests/unit/services/test_group_members.py`.
- [X] T072 [US2] Add group-scope schedule validation tests in `tests/unit/services/test_schedule_group_scope.py`.

**Checkpoint**: User Stories 1 and 2 both work independently; multi-repository isolation is proven.

---

## Phase 5: User Story 3 - Observe and Control Scheduled Batches (Priority: P3)

**Goal**: Operators can list schedules and batches, inspect per-repository outcomes and Draft PR
links, pause/resume/delete schedules, trigger a schedule immediately, and cancel a batch or item.

**Independent Test**: After a batch completes, inspect the summary and per-repository reasons;
pause/resume a schedule and verify the next occurrence; cancel a queued item and confirm the
cancellation is recorded.

### Tests for User Story 3

- [X] T073 [P] [US3] Contract tests for `schedule list/show/delete/run-now` in `tests/contract/test_cli_schedule_us3.py`.
- [X] T074 [P] [US3] Contract tests for `batch list/show/cancel` in `tests/contract/test_cli_batch_us3.py`.
- [X] T075 [P] [US3] Integration test for pause, resume, cancel, and run-now in `tests/integration/test_schedule_control.py`.

### Implementation for User Story 3

- [X] T076 [US3] Implement schedule list, show, delete, and run-now in `src/scm_agent/services/schedule_service.py` and `src/scm_agent/cli/commands/schedule.py`.
- [X] T077 [US3] Implement batch list and show with per-item reasons, run IDs, and Draft PR links in `src/scm_agent/services/batch_service.py` and `src/scm_agent/cli/commands/batch.py`.
- [X] T078 [US3] Implement batch and item cancellation with best-effort running-work handling in `src/scm_agent/services/batch_service.py`.
- [X] T079 [US3] Implement manual `run-now` batches without changing the schedule's next occurrence in `src/scm_agent/services/schedule_service.py`.
- [X] T080 [US3] Implement the scheduler loop in `src/scm_agent/workers/scheduler_loop.py`, ticking and executing queued batches.
- [X] T081 [US3] Implement `scheduler run` and `scheduler tick --now` in `src/scm_agent/cli/commands/scheduler.py`.
- [X] T082 [US3] Implement lease acquire, renew, release, and contention handling in `src/scm_agent/services/scheduler_lease.py`.
- [X] T083 [US3] Include recent schedules and batches in `group show` output in `src/scm_agent/cli/commands/group.py`.
- [X] T084 [US3] Add empty, loading, and error states plus JSON shapes for all new commands in `src/scm_agent/cli/commands/`.
- [X] T085 [US3] Emit operator audit events for pause, resume, delete, run-now, and cancellation in `src/scm_agent/services/automation_audit_service.py`.
- [X] T086 [US3] Add in-flight pause/delete behavior tests in `tests/integration/test_schedule_inflight.py`.
- [X] T087 [US3] Add tests that run-now does not change `next_run_at` in `tests/integration/test_schedule_run_now.py`.
- [X] T088 [US3] Add queued and running item cancellation tests in `tests/integration/test_batch_cancel.py`.
- [X] T089 [US3] Add batch-show link and reason tests in `tests/contract/test_batch_show_details.py`.
- [X] T090 [US3] Add `scheduler tick --now` contract coverage in `tests/contract/test_cli_scheduler_tick.py`.
- [X] T091 [US3] Add scheduler lease contention tests in `tests/integration/test_scheduler_lease.py`.
- [X] T092 [US3] Add manual versus scheduled per-repository lock tests in `tests/integration/test_manual_scheduled_lock.py`.
- [X] T093 [US3] Add batch summary count tests in `tests/unit/services/test_batch_summary.py`.
- [X] T094 [US3] Add schedule and batch history retention tests in `tests/integration/test_scheduling_retention.py`.
- [X] T095 [US3] Add end-to-end observe/control coverage in `tests/e2e/test_schedule_observe_control.py`.

**Checkpoint**: User Story 3 is independently testable; operators can observe and control schedules.

---

## Phase 6: User Story 4 - Unattended Safety and Fairness (Priority: P4)

**Goal**: Preserve safety and determinism under overlap, downtime, DST, rate limits, concurrency,
cancellation, and audit review.

**Independent Test**: Create overlapping schedules, simulate a repository awaiting human review,
and simulate downtime across an occurrence; confirm one active run, deterministic skips, no merge,
and complete audit records.

### Tests for User Story 4

- [X] T096 [P] [US4] DST spring-forward and fall-back recurrence tests in `tests/unit/domain/test_recurrence_dst.py`.
- [X] T097 [P] [US4] Overlap, lease, and occurrence-idempotency tests in `tests/integration/test_scheduler_overlap.py`.
- [X] T098 [P] [US4] Missed-occurrence and catch-up tests in `tests/integration/test_scheduler_catchup.py`.
- [ ] T099 [P] [US4] No-merge, upstream-unchanged, and guardrail tests for scheduled batches in `tests/e2e/test_scheduled_safety.py`.

### Implementation for User Story 4

- [ ] T100 [US4] Implement DST adjustment and audit details in `src/scm_agent/domain/recurrence.py`.
- [X] T101 [US4] Implement `previous_occurrence_running` overlap detection in `src/scm_agent/services/scheduler_service.py`.
- [X] T102 [US4] Implement missed-occurrence grace and 24-occurrence catch-up cap in `src/scm_agent/services/scheduler_service.py`.
- [X] T103 [US4] Implement stale lease takeover and heartbeat expiry in `src/scm_agent/services/scheduler_lease.py`.
- [X] T104 [US4] Enforce unique scheduled occurrence idempotency in `src/scm_agent/services/scheduler_service.py` and `src/scm_agent/adapters/persistence/models.py`.
- [X] T105 [US4] Enforce per-repository locks across manual and scheduled runs in `src/scm_agent/services/run_service.py` and `src/scm_agent/services/batch_executor.py`.
- [X] T106 [US4] Implement deferred/time-budget item handling in `src/scm_agent/services/batch_executor.py`.
- [X] T107 [US4] Implement best-effort cancellation semantics in `src/scm_agent/services/batch_executor.py`.
- [X] T108 [US4] Complete automation audit coverage for all schedule, batch, and item actions in `src/scm_agent/services/automation_audit_service.py`.
- [X] T109 [US4] Implement scheduler loop signal handling, graceful shutdown, and lease release in `src/scm_agent/workers/scheduler_loop.py`.
- [ ] T110 [US4] Add rate-limit and failure-isolation tests in `tests/integration/test_scheduler_rate_limits.py`.
- [X] T111 [US4] Add in-flight batch survival tests for pause and delete in `tests/integration/test_schedule_inflight_safety.py`.
- [X] T112 [US4] Add batch status transition tests in `tests/unit/domain/test_batch_status.py`.
- [X] T113 [US4] Add empty and all-skipped batch tests in `tests/integration/test_batch_empty.py`.
- [ ] T114 [US4] Add end-to-end scheduled safety coverage in `tests/e2e/test_scheduled_safety.py`.
- [ ] T115 [US4] Add cross-process per-repository lock tests in `tests/integration/test_cross_process_lock.py`.
- [X] T116 [US4] Add deterministic missed-occurrence tests in `tests/integration/test_scheduler_missed_occurrence.py`.
- [ ] T117 [US4] Add DST audit-detail tests in `tests/integration/test_scheduler_dst_audit.py`.

**Checkpoint**: All four user stories are independently functional and safety-bounded.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Improvements that affect multiple user stories.

- [X] T118 [P] Add scheduler tick and due-query latency benchmarks in `tests/performance/test_scheduler_latency.py`, targeting p95 <200 ms with no due schedules and <2 s with 100 due schedules.
- [X] T119 [P] Add batch startup and concurrency benchmarks in `tests/performance/test_batch_startup.py`, targeting 95% of batches starting within 5 minutes.
- [X] T120 [P] Update `docs/runbook.md` with scheduler operation, lease recovery, missed occurrences, and batch cancellation.
- [X] T121 [P] Update `README.md` with group/schedule/batch/scheduler usage and safety notes.
- [X] T122 [P] Update `quickstart.md` and validate the commands against the implemented interface.
- [X] T123 [P] Add an operator scheduling guide in `docs/scheduling.md`.
- [X] T124 [P] Add an `[Unreleased]` entry for scheduled multi-repository runs in `CHANGELOG.md`.
- [X] T125 Enforce 80% total coverage and changed-line coverage in `pyproject.toml` and add missing tests under `tests/`.
- [ ] T126 Refactor duplication across `src/scm_agent/services/scheduler_service.py`, `src/scm_agent/services/batch_service.py`, and `src/scm_agent/services/batch_executor.py`.
- [X] T127 Verify `migrations/versions/0002_scheduled_runs.py` upgrade and downgrade on a temporary database.
- [X] T128 Run the scheduling quickstart end-to-end and fix issues in `quickstart.md` and implementation.
- [X] T129 Perform the final constitution compliance review against `.specify/memory/constitution.md` and record the result in the PR description.
- [X] T130 Confirm `.github/workflows/ci.yml` covers the new scheduling tests, Docker tests, and coverage gate.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately.
- **Foundational (Phase 2)**: Depends on Setup — **BLOCKS all user stories**.
- **User Stories (Phases 3–6)**: All depend on Foundational completion.
  - US1 is the MVP and should be completed first.
  - US2 builds on US1's batch/tick path but can be tested with seeded groups and batches.
  - US3 builds on US1/US2 observation data and can be tested with seeded schedules/batches.
  - US4 hardens the cross-cutting behavior and should follow US1–US3.
- **Polish (Phase 7)**: Depends on all desired user stories being complete.

### User Story Dependencies

- **US1 (P1)**: Starts after Foundational; no dependency on other stories.
- **US2 (P2)**: Starts after Foundational; integrates with US1 but is independently testable with a
  seeded group and batch.
- **US3 (P3)**: Starts after Foundational; consumes schedule/batch data and can be tested with
  seeded records.
- **US4 (P4)**: Starts after Foundational; hardens recurrence, lease, overlap, missed occurrences,
  concurrency, and audit across all stories.

### Within Each User Story

- Tests MUST be written and MUST fail before implementation.
- Domain models and persistence before services.
- Services before CLI integration.
- Core implementation before end-to-end tests.
- Story complete before moving to the next priority, unless staffing allows parallel work.

### Parallel Opportunities

- Setup tasks T003–T007 can run in parallel after T001–T002.
- Foundational tasks marked [P] can run in parallel within Phase 2.
- US1 tests T031–T033 can run in parallel.
- US2 tests T051–T053 can run in parallel.
- US3 tests T073–T075 can run in parallel.
- US4 tests T096–T099 can run in parallel.
- Polish tasks T118–T124 can run in parallel.

---

## Parallel Example: User Story 1

```bash
# Launch independent tests first:
Task: "Contract test for schedule commands in tests/contract/test_cli_schedule_us1.py"
Task: "Integration test for a single-repo due schedule in tests/integration/test_schedule_single_repo.py"
Task: "Unit test for schedule lifecycle in tests/unit/services/test_schedule_service_us1.py"

# Then implement independent command modules:
Task: "Schedule CLI commands in src/scm_agent/cli/commands/schedule.py"
Task: "Batch run command in src/scm_agent/cli/commands/batch.py"
```

## Parallel Example: User Story 2

```bash
Task: "Group CLI contract tests in tests/contract/test_cli_group.py"
Task: "Multi-repo integration test in tests/integration/test_multi_repo_batch.py"
Task: "Eligibility and dedupe tests in tests/unit/services/test_batch_eligibility.py"
```

## Parallel Example: User Story 3

```bash
Task: "Schedule control contract tests in tests/contract/test_cli_schedule_us3.py"
Task: "Batch control contract tests in tests/contract/test_cli_batch_us3.py"
Task: "Control integration tests in tests/integration/test_schedule_control.py"
```

## Parallel Example: User Story 4

```bash
Task: "DST tests in tests/unit/domain/test_recurrence_dst.py"
Task: "Overlap and lease tests in tests/integration/test_scheduler_overlap.py"
Task: "Missed-occurrence tests in tests/integration/test_scheduler_catchup.py"
Task: "Scheduled safety tests in tests/e2e/test_scheduled_safety.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational (critical — blocks all stories).
3. Complete Phase 3: US1.
4. **STOP and VALIDATE**: Run the single-repository scheduled quickstart and confirm Draft PR only.
5. Demo the scheduled single-repo workflow.

### Incremental Delivery

1. Setup + Foundational → scheduling foundation ready.
2. US1 → recurring single-repository maintenance.
3. US2 → explicit repository groups and multi-repo batches.
4. US3 → operator observation and control.
5. US4 → lease, overlap, missed occurrences, DST, concurrency, and audit hardening.
6. Polish → performance, docs, retention, coverage, and CI.

### Parallel Team Strategy

1. Team completes Setup + Foundational together.
2. Once Foundational is done:
   - Developer A: US1 (MVP).
   - Developer B: US2 (groups and multi-repo batches), using seeded schedules.
   - Developer C: US3 (observation and control), using seeded batches.
   - Developer D: US4 (safety/fairness), using recurrence and concurrency fixtures.
3. Integrate and run the full quickstart before release.

---

## Notes

- [P] tasks touch different files and have no incomplete dependencies.
- [Story] labels map each task to a user story for traceability.
- Tests are mandatory for this project because the constitution requires them, even though the
  task template marks them optional.
- Verify tests fail before implementing.
- Commit after each task or logical group using Conventional Commits.
- Stop at any checkpoint to validate the story independently.
- Avoid vague tasks, same-file conflicts, and cross-story dependencies that break independence.
