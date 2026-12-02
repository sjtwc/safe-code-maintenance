# Tasks: Autonomous Code Maintenance Agent

**Input**: Design documents from `/specs/001-autonomous-code-agent/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/, quickstart.md

**Tests**: Required by the project constitution (Testing Standards), even though the task template
marks them optional. Test tasks MUST be written first and MUST fail before implementation.

**Organization**: Tasks are grouped by user story to enable independent implementation and
testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3, US4)
- Every task includes an exact file path

## Path Conventions

Single project at the repository root: `src/scm_agent/`, `tests/`, `docker/`, `migrations/`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [X] T001 Create the directory structure from plan.md: `src/scm_agent/` with `cli/commands/`, `domain/`, `agent/nodes/`, `agent/prompts/`, `services/`, `adapters/{github,sandbox,persistence,artifacts,model,checks,secrets}/`, `analyzers/`, `policies/`, `workers/`; plus `tests/{unit,contract,integration,e2e,fixtures}/`, `docker/sandbox/`, and `migrations/versions/`.
- [X] T002 Initialize the PEP 621 project in `pyproject.toml` for Python 3.12 with runtime dependencies (LangGraph, `langchain-openai`, Pydantic v2, Typer, SQLAlchemy 2.0, Alembic, PyGithub, Docker SDK, `detect-secrets`, `structlog`, `tenacity`, `pydantic-settings`, `packaging`, `pip-audit`) and the console script `scm-agent = "scm_agent.cli.app:main"`.
- [X] T003 [P] Configure ruff, ruff-format, mypy strict, pytest, and coverage gate 80% in `pyproject.toml`; add `tests` to the pytest path.
- [X] T004 [P] Create `.env.example` documenting every variable in `src/scm_agent/config.py`, including `GITHUB_TOKEN`, `GITHUB_BOT_LOGIN`, `LLM_MODEL`, `LLM_API_KEY`, `SCM_DATABASE_URL`, `SCM_ARTIFACT_DIR`, `SANDBOX_IMAGE`, `MAX_FILES_CHANGED`, `MAX_LINES_CHANGED`, and retention settings.
- [X] T005 [P] Extend `.pre-commit-config.yaml` with ruff and mypy hooks while keeping the existing commitizen commit-msg and pre-push hooks.
- [X] T006 [P] Create the sandbox image in `docker/sandbox/Dockerfile` and `docker/sandbox/entrypoint.sh` with Python 3.12 slim, non-root `sandbox` user, git, build tools, `uv`, and `pip`.
- [X] T007 [P] Configure Alembic in `alembic.ini` and `migrations/env.py` to use `SCM_DATABASE_URL` and the SQLAlchemy metadata from `src/scm_agent/adapters/persistence/models.py`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T008 Implement settings in `src/scm_agent/config.py` using `pydantic-settings`: load `.env`, validate required values, reject an empty `GITHUB_TOKEN` or `LLM_MODEL`, and expose typed settings without logging secrets.
- [X] T009 [P] Implement structured JSON logging and redaction in `src/scm_agent/logging.py` for keys matching `token`, `secret`, `password`, `authorization`, and `api_key`; include `run_id` correlation.
- [X] T010 [P] Implement enums in `src/scm_agent/domain/enums.py`: `RunStatus` (`queued`, `analyzing`, `change_prepared`, `validating`, `draft_pr_created`, `awaiting_human`, `completed`, `failed`, `abandoned`), `RunOutcome` (`merged`, `closed_unmerged`), `CandidateKind` (`dependency_upgrade`, `bug_fix`), `RiskLevel` (`low`, `medium`, `high`), `ValidationPhase`, `ValidationStatus`, `ActorType`, `DecisionAction`, `PullRequestState`, `GuardrailStatus`, and `ArtifactKind`.
- [X] T011 [P] Implement the typed error taxonomy and exit-code mapping in `src/scm_agent/domain/errors.py` for access, unsupported repository, no candidate, baseline failure, guardrail violation, validation failure, GitHub rate limit/unavailability, sandbox error, timeout, conflict, and concurrent run.
- [X] T012 Implement domain models in `src/scm_agent/domain/models.py` for RepositoryConnection, MaintenanceRun, CandidateChange, ProposedChangeSet, ValidationResult, DraftPullRequest, HumanDecision, AuditEvent, and GuardrailPolicy, including confidence range `0..1`, non-negative attempt/count fields, and terminal-state rules.
- [X] T013 [P] Define ports in `src/scm_agent/domain/ports.py` for `RepositoryHost`, `SandboxRunner`, `RunStore`, `ArtifactStore`, `ModelClient`, `CheckRunner`, `SecretScanner`, `Clock`, and `IdGenerator`.
- [X] T014 Implement the SQLite engine in `src/scm_agent/adapters/persistence/db.py` and apply `PRAGMA foreign_keys = ON;`, `PRAGMA journal_mode = WAL;`, `PRAGMA busy_timeout = 5000;`, and `PRAGMA synchronous = NORMAL;` on every connection.
- [X] T015 Implement SQLAlchemy ORM models in `src/scm_agent/adapters/persistence/models.py` for all tables in data-model.md, including `ux_runs_active_repo` (`status NOT IN ('completed','failed','abandoned')`), `ux_candidates_selected` (`selected = 1`), `CHECK (confidence >= 0 AND confidence <= 1)`, `CHECK (branch_name LIKE 'agent/%')`, `UNIQUE (run_id, phase, attempt)`, `UNIQUE (run_id, seq)`, `UNIQUE (repository_id, number)`, `CHECK (state <> 'merged' OR merged_at IS NOT NULL)`, `CHECK (max_files > 0)`, and `CHECK (max_lines > 0)`.
- [X] T016 Create the initial Alembic migration in `migrations/versions/0001_initial.py` with every table, foreign key, CHECK constraint, unique constraint, and partial unique index from data-model.md; verify `alembic upgrade head` on a temp database.
- [X] T017 Implement persistence repositories in `src/scm_agent/adapters/persistence/repositories.py` and unit tests in `tests/unit/adapters/test_repositories.py`, covering one active run per repository, one selected candidate per run, and append-only audit semantics.
- [X] T018 Implement the run state machine in `src/scm_agent/domain/state_machine.py` and tests in `tests/unit/domain/test_state_machine.py` using the exact transition table in `contracts/run-state.md`; reject transitions from terminal states.
- [X] T019 Implement the audit service in `src/scm_agent/services/audit_service.py` and tests in `tests/unit/services/test_audit_service.py`, enforcing monotonic `seq` per run and redacting `details_json`.
- [X] T020 Implement the local artifact store in `src/scm_agent/adapters/artifacts/local_store.py` and tests in `tests/unit/adapters/test_artifact_store.py`, rejecting absolute paths and `..` traversal and recording `sha256` and `size_bytes`.
- [X] T021 Implement the Typer app skeleton, global flags (`--json`, `--no-color`, `--verbose`, `--debug`), output formatter, and exit-code handling in `src/scm_agent/cli/app.py` and `src/scm_agent/cli/output.py`, with tests in `tests/unit/cli/test_app.py`.
- [X] T022 Implement the GitHub adapter skeleton, permission preflight, operation allowlist, and error mapping in `src/scm_agent/adapters/github/client.py` and `src/scm_agent/adapters/github/permissions.py`, with contract tests in `tests/contract/test_github_client.py`.
- [X] T023 Implement the Docker sandbox runner in `src/scm_agent/adapters/sandbox/docker_runner.py` and contract tests in `tests/contract/test_sandbox_runner.py` for prepare (`network enabled`) and verify (`--network none`) phases, resource limits, cleanup, and timeout handling.
- [X] T024 [P] Implement the model client port and a deterministic fake in `src/scm_agent/adapters/model/client.py` and `tests/fixtures/fake_model.py`; the real client uses an OpenAI-compatible endpoint via `langchain-openai`.
- [X] T025 [P] Implement check discovery and execution in `src/scm_agent/adapters/checks/discovery.py` and `src/scm_agent/adapters/checks/runner.py`, with tests in `tests/unit/adapters/test_checks.py`; a repository with no discoverable checks is unsupported.
- [X] T026 [P] Implement guardrail policy, protected paths, and secret scanning in `src/scm_agent/policies/guardrails.py`, `src/scm_agent/policies/protected_paths.py`, and `src/scm_agent/adapters/secrets/scanner.py`, with unit tests in `tests/unit/policies/`; fail closed on findings.
- [X] T027 Implement concurrency enforcement in `src/scm_agent/services/run_service.py`: a database-backed one-active-run-per-repository lock and an in-process semaphore for at most four concurrent runs, with tests in `tests/unit/services/test_concurrency.py`.
- [X] T028 Implement the recovery service in `src/scm_agent/services/recovery_service.py` and tests in `tests/integration/test_recovery.py`; stale runs become `failed` with `error_code = stale_run`, orphan containers are removed, and unpublished branches are cleaned up.
- [X] T029 Implement the LangGraph skeleton and typed state in `src/scm_agent/agent/graph.py` and `src/scm_agent/agent/state.py` with node stubs for validate access, analyze, select candidate, prepare workspace, baseline validation, apply change, guardrail review, post-change validation, and create Draft PR; add state tests in `tests/unit/agent/test_graph_state.py`.
- [X] T030 Implement `scm-agent config validate` and `scm-agent db upgrade` in `src/scm_agent/cli/commands/admin.py` with tests in `tests/contract/test_cli_admin.py`; validate Docker, sandbox image, database, GitHub token, and model endpoint.

**Checkpoint**: Foundation ready — user story implementation can now begin.

---

## Phase 3: User Story 1 - Generate a Reviewable Draft PR (Priority: P1) 🎯 MVP

**Goal**: Analyze a repository, select one safe candidate, apply it on an isolated fork branch,
validate it in the sandbox, and open a Draft PR with evidence.

**Independent Test**: Start a run on a fixture Python repository with a known dependency upgrade
and passing baseline checks. Confirm a Draft PR appears with the change and evidence, and that the
upstream default branch is unchanged.

### Tests for User Story 1

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation.**

- [X] T031 [P] [US1] Contract test for `run start`, `run status`, and `run report` output and exit codes in `tests/contract/test_cli_run.py`.
- [X] T032 [P] [US1] Integration test for the happy path with fake GitHub, fake model, and fake sandbox in `tests/integration/test_run_happy_path.py`.
- [X] T033 [P] [US1] End-to-end test with a local bare git repository, fake GitHub host, and real Docker sandbox in `tests/e2e/test_draft_pr_flow.py`.

### Implementation for User Story 1

- [X] T034 [US1] Implement repository registration, upstream access verification, fork creation/reuse, and check-command storage in `src/scm_agent/services/repository_service.py`; add tests in `tests/unit/services/test_repository_service.py`.
- [X] T035 [US1] Implement the dependency analyzer in `src/scm_agent/analyzers/dependencies.py` using the PyPI JSON API, `packaging`, and `pip-audit`; include tests in `tests/unit/analyzers/test_dependencies.py`.
- [X] T036 [US1] Implement the bug-fix analyzer in `src/scm_agent/analyzers/bug_fixes.py` for targeted deterministic failing tests; include tests in `tests/unit/analyzers/test_bug_fixes.py`.
- [X] T037 [US1] Implement candidate ranking and selection in `src/scm_agent/services/candidate_service.py` with the order security fix > patch/minor upgrade > bug fix; at most one selected candidate; tests in `tests/unit/services/test_candidate_service.py`.
- [X] T038 [US1] Implement workspace preparation in `src/scm_agent/adapters/sandbox/workspace.py`: clone upstream, add the fork remote, create `agent/<run-id>-<slug>` from the default branch, and never write to upstream; tests in `tests/integration/test_workspace.py`.
- [X] T039 [US1] Implement the baseline validation node in `src/scm_agent/agent/nodes/baseline_validation.py`, recording every check result and the targeted failure for bug fixes; tests in `tests/unit/agent/nodes/test_baseline_validation.py`.
- [X] T040 [US1] Implement the change application node in `src/scm_agent/agent/nodes/apply_change.py` for dependency-file edits and validated LLM patches; tests in `tests/unit/agent/nodes/test_apply_change.py`.
- [X] T041 [US1] Implement the post-change validation node and single repair loop in `src/scm_agent/agent/nodes/post_change_validation.py`; tests in `tests/unit/agent/nodes/test_post_change_validation.py`.
- [X] T042 [US1] Implement Draft PR creation in `src/scm_agent/agent/nodes/create_draft_pr.py` with the required body sections, `draft: true`, and idempotent PR reuse; tests in `tests/unit/agent/nodes/test_create_draft_pr.py`.
- [X] T043 [US1] Implement the validate-access, analyze-repository, select-candidate, and prepare-workspace nodes in `src/scm_agent/agent/nodes/`; add tests for each node under `tests/unit/agent/nodes/`.
- [X] T044 [US1] Wire the US1 LangGraph edges in `src/scm_agent/agent/graph.py` from `queued` through `awaiting_human`, including failure and no-candidate branches; tests in `tests/unit/agent/test_graph_flow.py`.
- [X] T045 [US1] Implement `run start` orchestration in `src/scm_agent/services/run_service.py`, including stage streaming, concurrency lock acquisition, and final run status; tests in `tests/unit/services/test_run_service.py`.
- [X] T046 [US1] Implement `run status`, `run list`, and `run report` CLI commands in `src/scm_agent/cli/commands/run.py` with human and `--json` output; tests in `tests/contract/test_cli_run.py`.
- [X] T047 [US1] Implement report aggregation in `src/scm_agent/services/report_service.py` for summary, rationale, risk, changed files, validation, guardrails, PR link, and limitations; tests in `tests/unit/services/test_report_service.py`.

**Checkpoint**: User Story 1 is fully functional and independently testable as the MVP.

---

## Phase 4: User Story 2 - Enforce the Human Approval Gate (Priority: P2)

**Goal**: Guarantee that the agent never merges, enables auto-merge, marks a PR ready for review,
or writes to the upstream default branch; stop at the Draft PR and record human decisions.

**Independent Test**: Seed a run with a Draft PR, run the gate and `sync` flows, and confirm the PR
remains Draft, no merge or auto-merge call occurs, and the upstream default branch is unchanged.

### Tests for User Story 2

- [X] T048 [P] [US2] Contract test asserting the GitHub adapter has no merge, auto-merge, or ready-for-review methods and never requests those endpoints in `tests/contract/test_github_no_merge.py`.
- [X] T049 [P] [US2] Integration test for the human gate with a seeded Draft PR in `tests/integration/test_human_gate.py`.

### Implementation for User Story 2

- [X] T050 [US2] Implement the permission preflight in `src/scm_agent/adapters/github/permissions.py`: refuse to run when the bot has upstream write access, and fail rather than escalate when cross-repository PR creation is denied; tests in `tests/unit/adapters/test_github_permissions.py`.
- [X] T051 [US2] Enforce the GitHub operation allowlist and Draft-only PR creation in `src/scm_agent/adapters/github/client.py`; add tests that the merge, auto-merge, and ready-for-review paths are absent.
- [X] T052 [US2] Harden the fork-only push path in `src/scm_agent/adapters/sandbox/workspace.py`: assert the branch starts with `agent/`, push only to the fork, and never write the upstream default branch; tests in `tests/integration/test_fork_only_push.py`.
- [X] T053 [US2] Implement decision polling in `src/scm_agent/services/decision_sync_service.py` for PR state, reviews, merge, and close events; record decisions without approving, requesting changes, or merging; tests in `tests/unit/services/test_decision_sync_service.py`.
- [X] T054 [US2] Implement `run cancel` and cancellation cleanup in `src/scm_agent/services/run_service.py`; a created Draft PR is left in place; tests in `tests/unit/services/test_run_cancel.py`.
- [X] T055 [US2] Implement the `sync` CLI command in `src/scm_agent/cli/commands/sync.py`; tests in `tests/contract/test_cli_sync.py`.
- [X] T056 [US2] Add the end-to-end human-gate test in `tests/e2e/test_human_gate.py`, asserting the Draft state and absence of merge/auto-merge/ready actions.

**Checkpoint**: User Stories 1 and 2 both work independently; the no-merge guarantee is proven.

---

## Phase 5: User Story 3 - Review Evidence and Audit Trail (Priority: P3)

**Goal**: Make every run reviewable and auditable with timestamps, candidates, checks, guardrails,
PR link, and human decisions.

**Independent Test**: After a completed run, open the run record and confirm the report contains
all required evidence; after a failed run, confirm the cause and side effects are recorded.

### Tests for User Story 3

- [X] T057 [P] [US3] Unit test for audit ordering, idempotency, and redaction in `tests/unit/services/test_audit_events.py`.
- [X] T058 [P] [US3] Contract test for report JSON and Markdown fields in `tests/contract/test_run_report.py`.

### Implementation for User Story 3

- [X] T059 [US3] Emit audit events for every state transition and node action in `src/scm_agent/services/audit_service.py` and the nodes under `src/scm_agent/agent/nodes/`; tests in `tests/unit/services/test_audit_coverage.py`.
- [X] T060 [US3] Implement report aggregation in `src/scm_agent/services/report_service.py` for repository, timestamps, candidates, selected candidate, changed files, validation, guardrails, PR, limitations, and decisions; tests in `tests/unit/services/test_report_service.py`.
- [X] T061 [US3] Persist check logs, sandbox logs, diffs, and reports through `src/scm_agent/adapters/artifacts/local_store.py` with `check_log`, `sandbox_log`, `diff`, and `report` kinds; tests in `tests/integration/test_artifacts.py`.
- [X] T062 [US3] Apply redaction to logs, artifacts, errors, and decision comments in `src/scm_agent/logging.py` and `src/scm_agent/services/audit_service.py`; tests in `tests/unit/test_redaction.py`.
- [X] T063 [US3] Add evidence fields to `run status` and `run list` in `src/scm_agent/cli/commands/run.py`; tests in `tests/contract/test_cli_evidence.py`.
- [X] T064 [US3] Add the audit completeness integration test in `tests/integration/test_audit_trail.py`, covering success, failure, and human-decision paths.

**Checkpoint**: User Story 3 is independently testable; every run is auditable.

---

## Phase 6: User Story 4 - Apply Safety Guardrails (Priority: P4)

**Goal**: Bound the blast radius by enforcing scope limits, protected paths, secret scanning, and
prompt-injection defenses, and by allowing major dependency upgrades only as high-risk security
fixes.

**Independent Test**: Attempt a change that exceeds scope limits, touches a protected path, or
contains a secret; confirm it is blocked and no Draft PR is created. Attempt a prompt-injection
fixture; confirm the model cannot exfiltrate or escape the patch boundary.

### Tests for User Story 4

- [X] T065 [P] [US4] Unit tests for scope limits, protected paths, and secret scanning in `tests/unit/policies/test_guardrails.py`.
- [X] T066 [P] [US4] Integration test for blocked changes and absence of a Draft PR in `tests/integration/test_guardrails.py`.

### Implementation for User Story 4

- [X] T067 [US4] Implement scope limits and the immutable guardrail snapshot in `src/scm_agent/policies/guardrails.py` with `max_files > 0`, `max_lines > 0`, and allowed change kinds; tests in `tests/unit/policies/test_scope_limits.py`.
- [X] T068 [US4] Implement protected-path rejection in `src/scm_agent/policies/protected_paths.py` for check configuration, authentication/authorization code, secret stores, and deployment configuration; tests in `tests/unit/policies/test_protected_paths.py`.
- [X] T069 [US4] Implement diff secret scanning with `detect-secrets` in `src/scm_agent/adapters/secrets/scanner.py`, blocking before commit and before PR creation; tests in `tests/unit/adapters/test_secret_scanner.py`.
- [X] T070 [US4] Implement prompt-injection defenses and structured patch validation in `src/scm_agent/agent/prompts/system.md`, `src/scm_agent/agent/prompts/bug_fix.md`, and `src/scm_agent/adapters/model/client.py`; tests in `tests/security/test_prompt_injection.py`.
- [X] T071 [US4] Implement the high-risk major-upgrade policy in `src/scm_agent/analyzers/dependencies.py`: major upgrades only for a security fix and labelled `high` risk; tests in `tests/unit/analyzers/test_major_upgrades.py`.
- [X] T072 [US4] Implement the targeted baseline reliability gate in `src/scm_agent/agent/nodes/baseline_validation.py`: a bug fix may proceed only when the target failure is attributable and reproducible, and post-change validation shows the target passing with no new failures; tests in `tests/unit/agent/nodes/test_targeted_baseline.py`.
- [X] T073 [US4] Add guardrail fields (scope, secret scan, protected paths) to the Draft PR body and report in `src/scm_agent/agent/nodes/create_draft_pr.py` and `src/scm_agent/services/report_service.py`; tests in `tests/contract/test_pr_body_guardrails.py`.
- [X] T074 [US4] Emit `guardrail.passed` and `guardrail.blocked` audit events in `src/scm_agent/services/audit_service.py` and the guardrail nodes; tests in `tests/unit/services/test_guardrail_audit.py`.
- [X] T075 [US4] Add the end-to-end guardrail test in `tests/e2e/test_guardrails.py` for scope, secret, protected-path, and prompt-injection scenarios.

**Checkpoint**: All four user stories are independently functional and safety-bounded.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Improvements that affect multiple user stories

- [X] T076 [P] Add CLI read-command and database latency benchmarks in `tests/performance/test_cli_latency.py`, targeting p95 <200 ms and DB reads p95 <50 ms.
- [X] T077 [P] Add sandbox startup and check-phase timing benchmarks in `tests/performance/test_sandbox_startup.py`, targeting startup <10 s.
- [X] T078 [P] Add security regression tests for token redaction, sandbox isolation, and prompt injection in `tests/security/`.
- [X] T079 [P] Add `.github/workflows/ci.yml` with lint, type check, unit, contract, integration, Docker-marked tests, end-to-end tests, coverage gate 80%, secret scan, and commitizen.
- [X] T080 [P] Update `README.md` and validate `quickstart.md` against the implemented commands and configuration.
- [X] T081 Run the full quickstart end-to-end and fix issues in `quickstart.md` and implementation.
- [X] T082 Enforce 80% total coverage and changed-line coverage in `pyproject.toml` and add missing tests under `tests/` until the gate passes.
- [X] T083 Create `docs/runbook.md` covering recovery, retention/purge, rate limits, token rotation, and incident response.
- [X] T084 Refactor `src/scm_agent/` for code quality: remove duplication appearing in three or more places, document public interfaces, and confirm no dead code or committed secrets.
- [X] T085 Perform the final constitution compliance review against `.specify/memory/constitution.md` and record the result in the PR description.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately.
- **Foundational (Phase 2)**: Depends on Setup completion — **BLOCKS all user stories**.
- **User Stories (Phases 3–6)**: All depend on Foundational completion.
  - US1 is the MVP and should be completed first.
  - US2, US3, and US4 may proceed in parallel with each other once US1's Draft PR path exists,
    but each also has seeded/independent tests that can start after Foundational.
- **Polish (Phase 7)**: Depends on all desired user stories being complete.

### User Story Dependencies

- **US1 (P1)**: Starts after Foundational. No dependency on other stories.
- **US2 (P2)**: Starts after Foundational; integrates with US1's Draft PR creation but is testable
  with a seeded Draft PR.
- **US3 (P3)**: Starts after Foundational; consumes run/audit data from US1 or seeded fixtures.
- **US4 (P4)**: Starts after Foundational; guardrails are testable independently and must also be
  wired into US1's change and PR paths.

### Within Each User Story

- Tests MUST be written and MUST fail before implementation.
- Models before services; services before CLI/endpoint integration.
- Core implementation before end-to-end integration.
- Story complete before moving to the next priority, unless staffing allows parallel work.

### Parallel Opportunities

- Setup tasks T003–T007 can run in parallel after T001–T002.
- Foundational tasks marked [P] can run in parallel within Phase 2.
- US1 tests T031–T033 can run in parallel.
- US2 tests T048–T049 can run in parallel.
- US3 tests T057–T058 can run in parallel.
- US4 tests T065–T066 can run in parallel.
- Polish tasks T076–T080 can run in parallel.

---

## Parallel Example: User Story 1

```bash
# Launch the independent tests first:
Task: "Contract test for run start/status/report in tests/contract/test_cli_run.py"
Task: "Integration happy-path test in tests/integration/test_run_happy_path.py"
Task: "End-to-end Draft PR test in tests/e2e/test_draft_pr_flow.py"

# Then implement independent analyzers in parallel:
Task: "Dependency analyzer in src/scm_agent/analyzers/dependencies.py"
Task: "Bug-fix analyzer in src/scm_agent/analyzers/bug_fixes.py"
```

## Parallel Example: User Story 2

```bash
Task: "No-merge contract test in tests/contract/test_github_no_merge.py"
Task: "Human-gate integration test in tests/integration/test_human_gate.py"
```

## Parallel Example: User Story 3

```bash
Task: "Audit ordering test in tests/unit/services/test_audit_events.py"
Task: "Report contract test in tests/contract/test_run_report.py"
```

## Parallel Example: User Story 4

```bash
Task: "Guardrail unit tests in tests/unit/policies/test_guardrails.py"
Task: "Guardrail integration test in tests/integration/test_guardrails.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational (critical — blocks all stories).
3. Complete Phase 3: User Story 1.
4. **STOP and VALIDATE**: Run the US1 independent test and the quickstart happy path.
5. Demo the Draft PR and confirm the upstream default branch is unchanged.

### Incremental Delivery

1. Setup + Foundational → foundation ready.
2. US1 → Draft PR MVP.
3. US2 → prove the human gate and no-merge guarantee.
4. US3 → make every run auditable.
5. US4 → add guardrails and prompt-injection defenses.
6. Polish → performance, security, CI, documentation, and coverage gates.

### Parallel Team Strategy

1. Team completes Setup + Foundational together.
2. Once Foundational is done:
   - Developer A: US1 (MVP).
   - Developer B: US2 (human gate), after US1's Draft PR path exists.
   - Developer C: US3 (audit and reporting), using seeded runs.
   - Developer D: US4 (guardrails), using seeded changes.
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

- T081 live validation completed on 2026-12-02 against
  `richardtwc/scm-agent-live-test` with `sjtwc` as the bot. The agent upgraded
  `packaging==24.0` to `24.2`, opened Draft PR #1, and left the upstream `main` unchanged. The
  human reviewer closed the PR without merging; `scm-agent sync` completed the run with outcome
  `closed_unmerged`.
- Live validation found and fixed four issues: fork sync required a `branch` body, relative
  workspace roots broke the clone destination, login-shell checks hid the sandbox virtualenv, and
  the dependency analyzer needed to select the highest same-major release when PyPI's latest is a
  new major.
