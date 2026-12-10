# Tasks: Onboarding Diagnostics Mode

**Input**: Design documents from `/specs/005-onboarding-diagnostics/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`

**Tests**: Required. The constitution mandates automated tests for every behavior change, and the plan defines unit, contract, integration, end-to-end, and security coverage. Test tasks are written first and must fail before implementation.

**Organization**: Tasks are grouped by user story so each story remains independently implementable and testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Maps to the user story in `spec.md` (`US1`–`US4`)
- Every task includes an exact file path

## Path Conventions

Single Python project: `src/scm_agent/` and `tests/` at repository root.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Add deterministic diagnostic fixtures, test skeletons, and configuration bounds.

- [X] T001 Create `tests/fixtures/diagnostics.py` with local repository builders and a fake read-only host helper, plus fixture repositories under `tests/fixtures/diagnostics/` for `ready/`, `no_checks/`, `inconsistent_uv/`, `mixed_lockfiles/`, `secret/`, and `busy/`
- [X] T002 [P] Create test module files `tests/unit/services/test_diagnostic_service.py`, `tests/unit/services/test_diagnostic_checks.py`, `tests/unit/adapters/test_diagnostic_store.py`, `tests/contract/test_cli_repo_doctor.py`, `tests/integration/test_diagnostic_ready.py`, `tests/integration/test_diagnostic_blocked.py`, `tests/integration/test_diagnostic_fleet.py`, `tests/e2e/test_diagnostic_flow.py`, and `tests/security/test_diagnostic_redaction.py`
- [X] T003 [P] Add diagnostic settings to `src/scm_agent/config.py`: `max_repository_lines` (default 50000, `gt=0`), `diagnostic_timeout_seconds` (default 120, `gt=0`), `diagnostic_max_scan_files` (default 2000, `gt=0`), and `diagnostic_max_parallel` (default 4, `gt=0`), each with an `SCM_*` alias

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Report models, persistence, read-only guard, and CLI/report scaffolding shared by every story.

**⚠️ CRITICAL**: Complete Phase 1 and Phase 2 before starting any user story.

- [X] T004 Add `DiagnosticScope` (`repository`, `group`), `DiagnosticStatus` (`ready`, `ready_with_warnings`, `blocked`, `unavailable`), `DiagnosticSeverity` (`info`, `warning`, `blocking`), and `DiagnosticCheckStatus` (`pass`, `warn`, `fail`, `skip`) to `src/scm_agent/domain/enums.py`
- [X] T005 Create `src/scm_agent/domain/diagnostics.py` with `DiagnosticRequest`, `DiagnosticCheck`, `RepositoryDiagnostic`, and `FleetDiagnosticSummary`; enforce unique check IDs, remediation required for `warn`/`fail`, a reason for every non-pass, `skip` naming its prerequisite, `blocked` requiring at least one blocking fail, and `ready` requiring no warnings or blocking fails
- [X] T006 [P] Add `DiagnosticRunRow` and `DiagnosticAuditEventRow` to `src/scm_agent/adapters/persistence/models.py`; quote the constraints: `scope_type IN ('repository','group')`, `goal IN ('auto','deps','bug')`, `duration_seconds >= 0`, scope target consistency (`repository` requires `repository_id` and no `group_id`; `group` requires `group_id` and no `repository_id`), and audit actions `diagnostic.started`, `diagnostic.completed`, `diagnostic.failed`, `diagnostic.unavailable`
- [X] T007 Create `migrations/versions/0005_onboarding_diagnostics.py` with revision `0005_onboarding_diagnostics` and `down_revision = "0004_dry_run_mode"`; create `diagnostic_runs` and `diagnostic_audit_events`, make the upgrade idempotent, and drop both tables in `downgrade()`
- [X] T008 Create `src/scm_agent/adapters/persistence/diagnostic_store.py` with `add_run`, `get_run`, `update_run`, `add_audit_event`, and `list_audit_events`; store only redacted report JSON and cascade audit events with the diagnostic
- [X] T009 Add `DiagnosticReadOnlyError` with code `diagnostic_read_only` to `src/scm_agent/domain/errors.py`
- [X] T010 [P] Reuse `RemoteWriteGuard` as the diagnostic host guard and add a store-level registration mutation guard in `src/scm_agent/services/diagnostic_checks.py`; any forbidden write raises `DiagnosticReadOnlyError`
- [X] T011 Wire `DiagnosticStore` and a `diagnostic_service` property into `src/scm_agent/cli/context.py`
- [X] T012 [P] Add the ordered check catalog constants (IDs, titles, severities) to `src/scm_agent/services/diagnostic_checks.py`
- [X] T013 [P] Create `src/scm_agent/services/diagnostic_report.py` with human rendering, stable JSON serialization, next-action derivation, and the mandatory preflight caveat
- [X] T014 [P] Add the `repo doctor` command skeleton with `--repo`, `--group`, `--goal`, repeatable `--check`, `--json`, `--save`, and `--timeout` options to `src/scm_agent/cli/commands/repo.py`
- [X] T015 Add unit tests for enum/model validation, constraint enforcement, report persistence, and audit persistence in `tests/unit/adapters/test_diagnostic_store.py` and `tests/unit/services/test_diagnostic_checks.py`
- [X] T016 Add a contract test skeleton for the report JSON shape and exit codes in `tests/contract/test_cli_repo_doctor.py`
- [X] T017 Add a local-git diagnostic fixture harness that clones a read-only fixture and wraps a fake host in `tests/fixtures/diagnostics.py`

**Checkpoint**: Foundation ready — report models, persistence, guards, and CLI/report scaffolding exist for every story.

---

## Phase 3: User Story 1 - Assess a Repository Before Onboarding (Priority: P1) 🎯 MVP

**Goal**: Assess an unregistered or registered repository read-only and return ready, ready-with-warnings, blocked, or unavailable with per-check results.

**Independent Test**: Run `repo doctor owner/name` against the ready fixture and the no-checks fixture; confirm the overall status, check results, and that registration, branches, forks, and PRs are unchanged.

### Tests for User Story 1 (write first, confirm they fail)

- [X] T018 [P] [US1] Unit-test access, registration, and size checks in `tests/unit/services/test_diagnostic_checks.py`
- [X] T019 [P] [US1] Unit-test check discovery, configuration, and readiness-caveat checks in `tests/unit/services/test_diagnostic_checks.py`
- [X] T020 [P] [US1] Unit-test overall aggregation for ready, ready-with-warnings, blocked, and unavailable in `tests/unit/services/test_diagnostic_service.py`
- [X] T021 [P] [US1] Integration-test the ready and no-checks fixtures end to end in `tests/integration/test_diagnostic_ready.py`
- [X] T022 [P] [US1] End-to-end-test the single-repository human-readable CLI output in `tests/e2e/test_diagnostic_flow.py`

### Implementation for User Story 1

- [X] T023 [US1] Implement `DiagnosticService` request handling, read-only clone, ordered check execution, and cleanup in `src/scm_agent/services/diagnostic_service.py`
- [X] T024 [US1] Implement the `access` check using `RepositoryHost.verify_access` and the default branch in `src/scm_agent/services/diagnostic_checks.py`
- [X] T025 [US1] Implement the `registration` check for unregistered, registered-active, and registered-inactive states in `src/scm_agent/services/diagnostic_checks.py`
- [X] T026 [US1] Implement the `size` check by counting tracked, non-binary lines from the clone and comparing to `max_repository_lines` in `src/scm_agent/services/diagnostic_checks.py`
- [X] T027 [US1] Implement the `checks` check using `CheckDiscovery.discover` in `src/scm_agent/services/diagnostic_checks.py`
- [X] T028 [US1] Implement the `configuration` check for GitHub and model configuration presence by goal in `src/scm_agent/services/diagnostic_checks.py`
- [X] T029 [US1] Implement the `readiness_caveat` check and overall status aggregation in `src/scm_agent/services/diagnostic_service.py`
- [X] T030 [US1] Implement the single-repository CLI flow, exit codes `0`/`2`/`3`/`4`, and human rendering in `src/scm_agent/cli/commands/repo.py`
- [X] T031 [US1] Persist the single-repository diagnostic run and `diagnostic.started`/`diagnostic.completed` audit events in `src/scm_agent/services/diagnostic_service.py`

**Checkpoint**: User Story 1 is fully functional and independently testable for ready, blocked, and unavailable repositories.

---

## Phase 4: User Story 2 - Understand Why a Repository Is Blocked (Priority: P2)

**Goal**: Provide actionable remediation for every non-pass, a stable machine-readable result, and the remaining dependency, active-work, branch, protected-path, and secret checks.

**Independent Test**: Run diagnostics against inconsistent-lockfile, secret, and busy fixtures; confirm blocking/warning reasons, ordered next actions, stable JSON check IDs, and zero secret values in output.

### Tests for User Story 2 (write first, confirm they fail)

- [X] T032 [P] [US2] Unit-test the `dependencies` check for manifest-only, mixed-manager, malformed, and inconsistent setups in `tests/unit/services/test_diagnostic_checks.py`
- [X] T033 [P] [US2] Unit-test the `secrets` and `protected_paths` checks, including scan truncation and redaction, in `tests/unit/services/test_diagnostic_checks.py`
- [X] T034 [P] [US2] Unit-test next-action ordering, deduplication, and remediation requirements in `tests/unit/services/test_diagnostic_checks.py`
- [X] T035 [P] [US2] Contract-test the JSON report shape and exit-code mapping in `tests/contract/test_cli_repo_doctor.py`
- [X] T036 [P] [US2] Security-test that tokens, credentials, private URLs, and secret values never reach output, persistence, or `--save` artifacts in `tests/security/test_diagnostic_redaction.py`

### Implementation for User Story 2

- [X] T037 [US2] Implement the `dependencies` check using the existing dependency detector in `src/scm_agent/services/diagnostic_checks.py`
- [X] T038 [US2] Implement the `protected_paths` informational check in `src/scm_agent/services/diagnostic_checks.py`
- [X] T039 [US2] Implement the bounded `secrets` check with a truncation warning at `diagnostic_max_scan_files` in `src/scm_agent/services/diagnostic_checks.py`
- [X] T040 [US2] Implement the `active_work` and `agent_branches` warning checks in `src/scm_agent/services/diagnostic_checks.py`
- [X] T041 [US2] Implement the remediation catalog plus ordered, deduplicated `next_actions` in `src/scm_agent/services/diagnostic_report.py`
- [X] T042 [US2] Implement `--json` output and the redacted `--save` report artifact in `src/scm_agent/cli/commands/repo.py` and `src/scm_agent/services/diagnostic_report.py`
- [X] T043 [US2] Persist the redacted report JSON and audit details in `src/scm_agent/services/diagnostic_service.py`

**Checkpoint**: A blocked or warning report is sufficient to decide what to fix and whether to onboard.

---

## Phase 5: User Story 3 - Assess a Group of Repositories (Priority: P3)

**Goal**: Assess an existing group with one independent result per repository, isolated failures, and ready/warning/blocked/unavailable totals.

**Independent Test**: Run `repo doctor --group` over a group containing ready, blocked, and missing repositories; confirm three results, accurate counts, and no runs or PRs.

### Tests for User Story 3 (write first, confirm they fail)

- [X] T044 [P] [US3] Unit-test fleet summary aggregation and count invariants in `tests/unit/services/test_diagnostic_service.py`
- [X] T045 [P] [US3] Unit-test isolation for missing, inactive, and unauthorized repositories in `tests/unit/services/test_diagnostic_service.py`
- [X] T046 [P] [US3] Integration-test a fleet with mixed outcomes in `tests/integration/test_diagnostic_fleet.py`
- [X] T047 [P] [US3] End-to-end-test group doctor human and JSON output in `tests/e2e/test_diagnostic_flow.py`

### Implementation for User Story 3

- [X] T048 [US3] Implement group scope resolution with deterministic repository ordering in `src/scm_agent/services/diagnostic_service.py`
- [X] T049 [US3] Implement the per-repository loop so a failure produces an `unavailable` report without stopping the fleet in `src/scm_agent/services/diagnostic_service.py`
- [X] T050 [US3] Implement fleet summary counts and overall fleet status in `src/scm_agent/services/diagnostic_report.py`
- [X] T051 [US3] Implement the `--group` CLI flow and errors for missing/empty groups in `src/scm_agent/cli/commands/repo.py`
- [X] T052 [US3] Implement bounded concurrency, per-repository timeout, and skipped/unavailable reasons in `src/scm_agent/services/diagnostic_service.py`
- [X] T053 [US3] Persist the fleet report and audit events in `src/scm_agent/services/diagnostic_service.py`
- [X] T054 [US3] Ensure group diagnostics record the group target label and never change group membership or registration in `src/scm_agent/services/diagnostic_service.py`

**Checkpoint**: Fleet diagnostics work independently and isolate failures.

---

## Phase 6: User Story 4 - Preserve Read-Only Safety and Consistency (Priority: P4)

**Goal**: Prove diagnostics never write, never execute repository code or the model, always clean up, and remain repeatable and redacted.

**Independent Test**: Run diagnostics with a write-capable host, inspect registration/fork/branch/commit/push/PR state, and confirm nothing changed; repeat after fixing a finding and confirm the status updates.

### Tests for User Story 4 (write first, confirm they fail)

- [X] T055 [P] [US4] Contract-test no registration, fork, branch, commit, push, PR, review, or configuration write with a write-capable host in `tests/integration/test_diagnostic_ready.py`
- [X] T056 [P] [US4] Integration-test unchanged registration list and upstream default-branch SHA in `tests/integration/test_diagnostic_ready.py`
- [X] T057 [P] [US4] Unit-test workspace cleanup on success, failure, and timeout in `tests/unit/services/test_diagnostic_service.py`
- [X] T058 [P] [US4] Integration-test repeatability: blocked before a fix and ready after the fix in `tests/integration/test_diagnostic_blocked.py`
- [X] T059 [P] [US4] Security-test audit events, JSON, human output, and saved artifacts for secret leakage in `tests/security/test_diagnostic_redaction.py`

### Implementation for User Story 4

- [X] T060 [US4] Wrap the host in the read-only guard and reject store-level registration mutations in `src/scm_agent/services/diagnostic_service.py` and `src/scm_agent/services/diagnostic_checks.py`
- [X] T061 [US4] Add `finally` cleanup and interruption handling to `src/scm_agent/services/diagnostic_service.py`
- [X] T062 [US4] Record `diagnostic.started`, `diagnostic.completed`, `diagnostic.failed`, and `diagnostic.unavailable` with `remote_side_effects: false` in `src/scm_agent/services/diagnostic_service.py`
- [X] T063 [US4] Ensure the diagnostic never runs repository commands, installs packages, starts the sandbox, or calls the model in `src/scm_agent/services/diagnostic_service.py` and `src/scm_agent/services/diagnostic_checks.py`
- [X] T064 [US4] Enforce deterministic catalog order and stable JSON ordering in `src/scm_agent/services/diagnostic_checks.py` and `src/scm_agent/services/diagnostic_report.py`
- [X] T065 [US4] Add a regression assertion that `ready` never authorizes delivery or creates a run/PR in `tests/integration/test_diagnostic_ready.py`

**Checkpoint**: All four user stories work independently, and read-only safety is proven by tests.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Documentation, performance, and full-gate validation.

- [X] T066 [P] Add `docs/diagnostics.md` and update `README.md` with readiness statuses, check catalog, remediation, fleet use, and the preflight caveat
- [X] T067 [P] Add `tests/performance/test_diagnostic_timing.py` benchmarking single-repo completion under 60 seconds and bounded scan/clone behavior
- [X] T068 [P] Update `docs/runbook.md` and `.env.example` with diagnostic operation, bounds, and troubleshooting
- [X] T069 Run quickstart scenarios 1–11 from `specs/005-onboarding-diagnostics/quickstart.md` against the fixtures and record results
- [X] T070 Run the full quality gates: `uv run pytest`, coverage ≥80%, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, and the secret scan
- [X] T071 Refactor shared check, remediation, and rendering helpers to remove duplication across `src/scm_agent/services/diagnostic_checks.py` and `src/scm_agent/services/diagnostic_report.py`
- [X] T072 Update `docs/scheduling.md` to note that diagnostics are recommended before enabling scheduled runs

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately.
- **Foundational (Phase 2)**: Depends on Phase 1 — blocks every user story.
- **User Stories (Phases 3–6)**: All depend on Phase 2.
  - US1 establishes the service, single-repo checks, and CLI.
  - US2 adds the remaining checks, remediation, JSON, and persistence details.
  - US3 depends on US1/US2 and adds fleet behavior.
  - US4 depends on US1–US3 and proves the read-only and cleanup guarantees.
- **Polish (Phase 7)**: Depends on all desired stories being complete.

### User Story Dependencies

- **US1 (P1)**: Starts after Foundational; no dependency on other stories.
- **US2 (P2)**: Starts after US1's service and CLI skeleton; independently testable with blocked fixtures.
- **US3 (P3)**: Starts after US1; independently testable with a group fixture.
- **US4 (P4)**: Starts after US1–US3; independently testable with no-write and repeatability fixtures.

### Within Each User Story

- Tests are written first and must fail.
- Models and persistence precede services.
- Services precede CLI integration.
- Core implementation precedes end-to-end validation.
- Complete one story before moving to the next priority.

---

## Parallel Execution Examples

### Setup

```text
Task: T001 Create diagnostic fixture builders and repositories
Task: T002 Create diagnostic test module skeletons
Task: T003 Add diagnostic settings to src/scm_agent/config.py
```

### Foundational

```text
Task: T006 Add diagnostic persistence rows
Task: T008 Implement the diagnostic store
Task: T010 Reuse the read-only host guard
Task: T012 Add the check catalog constants
Task: T013 Add report rendering helpers
Task: T014 Add the repo doctor CLI skeleton
```

### User Story 1 tests

```text
Task: T018 Unit-test access, registration, and size
Task: T019 Unit-test checks, configuration, and caveat
Task: T020 Unit-test status aggregation
Task: T021 Integration-test ready and no-checks
Task: T022 End-to-end-test single-repo CLI output
```

### User Stories 2 and 3 after US1

```text
Task: T037 Implement the dependencies check
Task: T039 Implement bounded secret scanning
Task: T041 Implement remediation and next actions
Task: T048 Implement group scope resolution
Task: T050 Implement fleet summary counts
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational.
3. Complete Phase 3: User Story 1 (`T018`–`T031`).
4. **STOP and validate**: run a ready and a no-checks diagnostic and confirm read-only behavior.
5. Demo the single-repository readiness report.

### Incremental Delivery

1. Setup + Foundational → models, persistence, guard, and CLI scaffold ready.
2. US1 → single-repository readiness assessment (MVP).
3. US2 → actionable remediation, remaining checks, JSON, and save.
4. US3 → fleet/group diagnostics.
5. US4 → read-only, cleanup, repeatability, and redaction proof.
6. Polish → docs, performance, and full gates.

### Parallel Team Strategy

1. Team completes Setup and Foundational together.
2. Developer A: US1 service and single-repo CLI.
3. Developer B: US2 checks and report rendering after US1's service lands.
4. Developer C: US3 fleet behavior after US1 aggregation is stable.
5. Developer D: US4 safety and repeatability tests after US1–US3.
6. Team completes Polish together.

---

## Notes

- `[P]` tasks touch different files and can run in parallel.
- `[Story]` labels map work to the acceptance scenarios in `spec.md`.
- Every task has an exact file path and is executable without extra context.
- Tests are mandatory under Constitution Principle II and must fail before implementation.
- Commit after each task or logical group using Conventional Commits.
- Stop at each checkpoint to validate the story independently.
