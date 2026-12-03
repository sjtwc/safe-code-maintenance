# Tasks: Lockfile-Aware Dependency Upgrades

**Input**: Design documents from `/specs/003-lockfile-aware-upgrades/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`

**Tests**: Required. The constitution mandates automated tests for every behavior change, and the plan defines unit, contract, integration, and end-to-end coverage. Test tasks are written first and must fail before implementation.

**Organization**: Tasks are grouped by user story so each story remains independently implementable and testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Maps to the user story in `spec.md` (`US1`–`US4`)
- Every task includes an exact file path

## Path Conventions

Single Python project: `src/scm_agent/` and `tests/` at repository root.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Add the tooling, package skeletons, and fixtures every story needs.

- [ ] T001 Add `tomlkit` as a runtime dependency in `pyproject.toml` and refresh `uv.lock`
- [ ] T002 Add a pinned Poetry installation to `docker/sandbox/Dockerfile`, rebuild `scm-agent-sandbox:dev`, and confirm `uv --version` and `poetry --version` run inside the container
- [ ] T003 [P] Add lockfile settings to `src/scm_agent/config.py`: `max_lockfile_packages` (default 50), `max_lockfile_lines` (default 1000), `max_lockfile_size_mb` (default 5), and `dependency_tool_timeout_seconds` (default 300), each with an `SCM_*` alias and a `> 0` constraint
- [ ] T004 [P] Create `src/scm_agent/analyzers/lockfiles/__init__.py` and `tests/unit/analyzers/lockfiles/__init__.py`
- [ ] T005 [P] Create the uv direct-upgrade fixture in `tests/fixtures/lockfiles/uv_direct/` with `pyproject.toml`, `uv.lock`, a pinned outdated direct dependency, and a passing check command
- [ ] T006 [P] Create the Poetry direct-upgrade fixture in `tests/fixtures/lockfiles/poetry_direct/` with `pyproject.toml`, `poetry.lock`, a pinned outdated direct dependency, and a passing check command
- [ ] T007 [P] Create negative fixtures in `tests/fixtures/lockfiles/`: `transitive_uv/` (vulnerable transitive package), `unsupported_pipenv/`, `inconsistent_uv/`, `churn_uv/`, and `source_change_uv/`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared domain models, persistence, detection, parsing, regeneration, and diff engine. No story work can start until this phase is complete.

**⚠️ CRITICAL**: Complete Phase 1 and Phase 2 before starting any user story.

- [ ] T008 Add lockfile enums to `src/scm_agent/domain/enums.py`: `DependencyManager` (`uv`, `poetry`), `LockfileFormat` (`uv_lock`, `poetry_lock`), `DependencyKind` (`direct`, `transitive`), `ChangeReason` (`security`, `outdated`), `ChurnClass` (`target`, `required_transitive`, `unrelated`), and `UpgradeOutcome` (`selected`, `rejected_no_compatible_version`, `rejected_constraint`, `rejected_churn`, `rejected_source_change`, `rejected_target_mismatch`, `rejected_validation`)
- [ ] T009 Create `src/scm_agent/domain/dependencies.py` with `DependencyPackage`, `DependencyEdge`, `DependencyGraph`, `DependencySnapshot`, `DependencyChange`, and `LockfileUpgradePlan`; enforce `package_count >= 0 AND package_count <= 2000`, `old_version IS NOT NULL OR new_version IS NOT NULL`, and `churn_class = 'unrelated'` only with a `rejected_*` outcome; store only a sanitized `source`
- [ ] T010 [P] Add `DependencySnapshotRow` and `DependencyChangeRow` to `src/scm_agent/adapters/persistence/models.py`; add nullable `max_lockfile_packages`, `max_lockfile_lines`, and `max_lockfile_size_mb` columns to `GuardrailSnapshotRow` with `> 0` checks; mirror the data model constraints: `manager IN ('uv','poetry')`, `kind IN ('direct','transitive')`, `reason IN ('security','outdated')`, `risk IN ('low','medium','high')`, `churn_class IN ('target','required_transitive','unrelated')`, `UNIQUE (run_id)`, `UNIQUE (snapshot_id, package, old_version, new_version)`, and the snapshot/package indexes
- [ ] T011 Create `migrations/versions/0003_lockfile_dependencies.py` with revision `0003_lockfile_dependencies` and `down_revision = "0002_scheduled_runs"`; create the dependency tables, add the guardrail columns, and drop both in `downgrade()`
- [ ] T012 Implement `src/scm_agent/adapters/persistence/dependency_store.py` with `add_snapshot`, `get_snapshot`, `add_changes`, and `list_changes`; enforce one snapshot per run and cascade deletes with the run
- [ ] T013 [P] Implement `src/scm_agent/analyzers/lockfiles/redaction.py` to redact credentials, tokens, and private index URLs from text and expose `sanitize_source(url)` for persisted sources
- [ ] T014 [P] Implement `src/scm_agent/analyzers/lockfiles/graph.py`: single-pass TOML graph construction, direct/transitive sets, adjacency maps, marker/extras-aware nodes, and chain lookup; cover it in `tests/unit/analyzers/lockfiles/test_graph.py`
- [ ] T015 [P] Implement `src/scm_agent/analyzers/lockfiles/uv.py`: parse `uv.lock`, read the format version, preserve sources/hashes/markers/extras, and run the uv consistency check without modifying files; cover it in `tests/unit/analyzers/lockfiles/test_uv.py`
- [ ] T016 [P] Implement `src/scm_agent/analyzers/lockfiles/poetry.py`: parse `poetry.lock`, read the format version, preserve sources/hashes/markers/extras, and run the Poetry lock consistency check without modifying files; cover it in `tests/unit/analyzers/lockfiles/test_poetry.py`
- [ ] T017 Implement `src/scm_agent/analyzers/lockfiles/detection.py`: locate the repository root, require exactly one supported pair, reject mixed/unsupported setups with `unsupported_lockfile_setup`, and reject bodies over 5 MB or 2,000 packages with `lockfile_too_large`; cover it in `tests/unit/analyzers/lockfiles/test_detection.py`
- [ ] T018 Implement `src/scm_agent/analyzers/lockfiles/updater.py`: run `uv lock --upgrade-package` or `poetry update` with the configured timeout, edit a direct constraint with `tomlkit` only when required, and verify the resolved target; cover it in `tests/unit/analyzers/lockfiles/test_updater.py`
- [ ] T019 [P] Implement `src/scm_agent/analyzers/lockfiles/diff.py`: classify every change as `target`, `required_transitive`, or `unrelated`, including source, format-version, and hash-only changes; cover it in `tests/unit/analyzers/lockfiles/test_diff.py`
- [ ] T020 [P] Implement `src/scm_agent/analyzers/lockfiles/vulnerabilities.py`: generate a temporary requirements file from the resolved graph, call the existing `pip-audit` integration, and return advisories for direct and transitive packages; cover it in `tests/unit/analyzers/lockfiles/test_vulnerabilities.py`
- [ ] T021 Wire the lockfile limits into `GuardrailPolicy` in `src/scm_agent/domain/models.py` and into guardrail snapshot creation in `src/scm_agent/services/guardrail_service.py` from `Settings`

**Checkpoint**: Foundation ready — detection, parsing, regeneration, diffing, storage, and policy plumbing exist for every story.

---

## Phase 3: User Story 1 - Upgrade a Direct Dependency in a Lockfile-Managed Repository (Priority: P1) 🎯 MVP

**Goal**: Detect a supported pair, select a compatible direct upgrade, move the manifest and lockfile together with the declared tool, install from the lockfile, validate, and open one Draft PR.

**Independent Test**: On `tests/fixtures/lockfiles/uv_direct/` (and the Poetry equivalent), start a run and confirm the manifest and lockfile change coherently, installation from the lockfile succeeds, checks pass, a Draft PR is created, and the upstream default branch is unchanged.

### Tests for User Story 1 (write first, confirm they fail)

- [ ] T022 [P] [US1] Unit-test direct candidate selection, constraint handling, same-major default, and deterministic ranking in `tests/unit/services/test_dependency_service.py`
- [ ] T023 [P] [US1] Contract-test detection, consistency, and failure codes (`unsupported_lockfile_setup`, `inconsistent_lockfile`, `no_compatible_version`, `target_not_resolved`) in `tests/contract/test_lockfile_contracts.py`
- [ ] T024 [P] [US1] Integration-test direct upgrade and install-from-lockfile for uv and Poetry in `tests/integration/test_lockfile_validation.py`
- [ ] T025 [P] [US1] End-to-end-test the direct-upgrade Draft PR flow in `tests/e2e/test_lockfile_upgrade.py`

### Implementation for User Story 1

- [ ] T026 [US1] Implement `DependencyService.plan` for direct dependencies in `src/scm_agent/services/dependency_service.py`, respecting declared constraints, markers, extras, and same-major policy, and selecting at most one target
- [ ] T027 [US1] Implement manifest constraint widening with `tomlkit` in `src/scm_agent/services/dependency_service.py`, applied only when the target is outside the current constraint and preserving formatting
- [ ] T028 [US1] Implement apply and verify in `src/scm_agent/services/dependency_service.py`: regenerate the lockfile, re-run the consistency check, parse the new graph, and require the resolved target to equal the selected version or reject with `target_not_resolved`, `resolution_conflict`, or `manifest_lock_mismatch`
- [ ] T029 [US1] Dispatch from `src/scm_agent/analyzers/dependencies.py` to the lockfile-aware path when a supported pair is detected, keeping the existing requirements/pyproject path unchanged otherwise
- [ ] T030 [US1] Integrate install-from-lockfile in `src/scm_agent/services/run_service.py::_install_dependencies` for uv and Poetry, with verification kept offline
- [ ] T031 [US1] Replace the regex pin rewrite for lockfile candidates in `src/scm_agent/services/run_service.py::_apply_dependency_change` with the `DependencyService` apply flow, while preserving the existing manifest-only path
- [ ] T032 [US1] Map unsupported, inconsistent, no-compatible-version, tool-failure, and target-mismatch outcomes to actionable error codes with no Draft PR in `src/scm_agent/services/run_service.py` and `src/scm_agent/domain/errors.py`
- [ ] T033 [US1] Record `dependency.detected`, `dependency.checked`, `dependency.selected`, `dependency.applied`, and `dependency.verified` audit events in `src/scm_agent/services/run_service.py`

**Checkpoint**: User Story 1 is fully functional on uv and Poetry fixtures and independently testable.

---

## Phase 4: User Story 2 - Upgrade a Transitive Dependency Safely (Priority: P2)

**Goal**: Identify a vulnerable transitive package and its chain, propose the minimal compatible upgrade, and reject changes that add, remove, or replace unrelated packages.

**Independent Test**: On `tests/fixtures/lockfiles/transitive_uv/`, confirm the agent reports the dependency chain, selects a compatible version, changes only the vulnerable package and packages required by its resolution, adds/removes nothing, and explains the security rationale.

### Tests for User Story 2 (write first, confirm they fail)

- [ ] T034 [P] [US2] Unit-test direct/transitive classification and chain lookup in `tests/unit/analyzers/lockfiles/test_graph.py`
- [ ] T035 [P] [US2] Unit-test transitive security selection and minimality in `tests/unit/services/test_dependency_service.py`
- [ ] T036 [P] [US2] Unit-test rejection of unrelated additions, removals, and replacements in `tests/unit/analyzers/lockfiles/test_diff.py`
- [ ] T037 [P] [US2] Integration-test a transitive upgrade and install-from-lockfile in `tests/integration/test_lockfile_validation.py`
- [ ] T038 [P] [US2] End-to-end-test a transitive security upgrade and its Draft PR explanation in `tests/e2e/test_lockfile_upgrade.py`

### Implementation for User Story 2

- [ ] T039 [US2] Implement transitive candidate discovery and dependency-chain construction in `src/scm_agent/services/dependency_service.py`, based on the lockfile adjacency graph
- [ ] T040 [US2] Prioritize security findings over non-security upgrades and attach advisory evidence from `src/scm_agent/analyzers/lockfiles/vulnerabilities.py` in `src/scm_agent/services/dependency_service.py`
- [ ] T041 [US2] Implement minimal-change selection in `src/scm_agent/services/dependency_service.py`: allow only the target and `required_transitive` packages and reject additions, removals, replacements, and source changes with `unrelated_churn`
- [ ] T042 [US2] Add the chain, old and new versions, security rationale, and risk to `CandidateChange.evidence` in `src/scm_agent/services/dependency_service.py`

**Checkpoint**: User Stories 1 and 2 both work independently on their fixtures.

---

## Phase 5: User Story 3 - Review Lockfile-Consistent Evidence (Priority: P3)

**Goal**: Persist the resolved graph and classified changes, then expose a reviewer-facing report and Draft PR body that explain what changed, why, the chain, validation, and residual risk.

**Independent Test**: After a lockfile-aware upgrade, run `scm-agent run report <run-id>` and inspect the Draft PR; confirm the manifest/lockfile diff, chain, validation, risk, and churn classification are present and no unrelated changes appear.

### Tests for User Story 3 (write first, confirm they fail)

- [ ] T043 [P] [US3] Unit-test snapshot and change persistence in `tests/unit/adapters/test_dependency_store.py`
- [ ] T044 [P] [US3] Unit-test `ReportService.build` and `render_markdown` dependency evidence in `tests/unit/services/test_report_service.py`
- [ ] T045 [P] [US3] Contract-test report and PR-body fields against `contracts/validation-and-report.md` in `tests/contract/test_lockfile_contracts.py`
- [ ] T046 [P] [US3] End-to-end-test that unrelated lockfile changes are absent and evidence is complete in `tests/e2e/test_lockfile_upgrade.py`

### Implementation for User Story 3

- [ ] T047 [US3] Persist the `DependencySnapshot` and `DependencyChange` records through `src/scm_agent/adapters/persistence/dependency_store.py` after selection and after a successful application
- [ ] T048 [US3] Extend `src/scm_agent/services/report_service.py::build` with `dependency_snapshot` and `dependency_changes`
- [ ] T049 [US3] Extend `src/scm_agent/services/report_service.py::render_markdown` with manager/tool version, direct/transitive status, old/new versions, constraint change, chain, churn classes, risk, and validation
- [ ] T050 [US3] Extend `src/scm_agent/services/run_service.py::_pr_body` with the sections `Summary`, `Why this change`, `Dependency chain`, `Risk`, `Changed files`, `Validation`, `Guardrails`, `Run`, and `Human action required`
- [ ] T051 [US3] Store the raw lockfile diff and dependency-tool output as redacted artifacts through `src/scm_agent/services/run_service.py` and `src/scm_agent/analyzers/lockfiles/redaction.py`
- [ ] T052 [US3] Emit `dependency.diffed`, `dependency.validated`, and `dependency.reported` audit events in `src/scm_agent/services/run_service.py`
- [ ] T053 [US3] Extend `src/scm_agent/cli/commands/run.py` report output so dependency evidence appears in both markdown and JSON, and add a CLI smoke test in `tests/unit/cli/test_cli_read.py`

**Checkpoint**: Reviewers can understand and trust a lockfile-aware upgrade from the report and Draft PR alone.

---

## Phase 6: User Story 4 - Enforce Lockfile Safety Policy (Priority: P4)

**Goal**: Preserve format, sources, hashes, markers, extras, and the runtime/platform range; exclude pre-release, yanked, and unjustified major upgrades; bound lockfile churn separately from source limits; keep delivery Draft-only.

**Independent Test**: Attempt an upgrade that switches a package source, hand-edits the lockfile, adds a dependency, or exceeds the churn allowance; confirm the change is blocked with a reason and no Draft PR is created.

### Tests for User Story 4 (write first, confirm they fail)

- [ ] T054 [P] [US4] Unit-test lockfile package/line/size allowances and separate source-file limits in `tests/unit/policies/test_guardrails.py`
- [ ] T055 [P] [US4] Unit-test rejection of source changes, format-version changes, and hash-only changes in `tests/unit/analyzers/lockfiles/test_updater.py`
- [ ] T056 [P] [US4] Unit-test pre-release, yanked, major-upgrade, and runtime/platform-range policy in `tests/unit/services/test_dependency_service.py`
- [ ] T057 [P] [US4] Contract-test one-Draft-PR and no-merge/no-auto-merge/no-ready-for-review behavior in `tests/contract/test_github_no_merge.py`
- [ ] T058 [P] [US4] Integration-test that scheduled and multi-repository runs use the same lockfile-aware path in `tests/integration/test_multi_repo_batch.py`

### Implementation for User Story 4

- [ ] T059 [US4] Implement lockfile-specific guardrails in `src/scm_agent/policies/guardrails.py`, checking `max_lockfile_packages`, `max_lockfile_lines`, and `max_lockfile_size_mb` separately from the normal source-file limits
- [ ] T060 [US4] Wire the lockfile limits through `src/scm_agent/services/guardrail_service.py` and `src/scm_agent/services/run_service.py::stage_guardrail_review`
- [ ] T061 [US4] Enforce source, format, hash, marker, and extras preservation in `src/scm_agent/analyzers/lockfiles/updater.py` and `src/scm_agent/analyzers/lockfiles/diff.py`; reject with `source_change` or `lockfile_format_changed`
- [ ] T062 [US4] Enforce major-upgrade, pre-release, yanked, and runtime/platform-range rules in `src/scm_agent/services/dependency_service.py`; major upgrades require security or explicit policy and are labelled `high` risk
- [ ] T063 [US4] Reject unrelated additions, removals, replacements, and hash-only changes in `src/scm_agent/analyzers/lockfiles/diff.py` with `unrelated_churn`
- [ ] T064 [US4] Confirm the scheduled and multi-repository paths reuse the same dependency service in `src/scm_agent/services/batch_executor.py` and `src/scm_agent/services/run_service.py`, and record the manager and policy in the audit trail
- [ ] T065 [US4] Verify `src/scm_agent/services/run_service.py::stage_create_draft_pr` creates at most one Draft PR and never merges, enables auto-merge, marks ready for review, or writes to the upstream default branch

**Checkpoint**: All four user stories work independently, and unsafe lockfile changes fail closed.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Documentation, performance, security, and full-gate validation.

- [ ] T066 [P] Add `docs/lockfile-upgrades.md` and update `README.md` plus release notes with supported uv/Poetry behavior and failure codes
- [ ] T067 [P] Add `tests/performance/test_lockfile_parsing.py` benchmarking parse p95 <1 s for 2,000 packages, diff p95 <2 s, and the 5 MB lockfile cap
- [ ] T068 [P] Add `tests/security/test_lockfile_redaction.py` proving credentials, tokens, and private index URLs never reach logs, artifacts, reports, or model context
- [ ] T069 Run quickstart scenarios 1–8 from `specs/003-lockfile-aware-upgrades/quickstart.md` against the fixtures and record the results
- [ ] T070 Run the full quality gates: `uv run pytest`, coverage ≥80%, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, and the secret scan
- [ ] T071 Refactor duplicated parsing/verification helpers across `src/scm_agent/analyzers/lockfiles/` and `src/scm_agent/services/dependency_service.py` when they appear three or more times, and remove dead or commented-out code
- [ ] T072 Update `docs/scheduling.md` to describe lockfile-aware behavior in scheduled and multi-repository runs

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately.
- **Foundational (Phase 2)**: Depends on Phase 1 — blocks every user story.
- **User Stories (Phases 3–6)**: All depend on Phase 2.
  - US1 is the MVP and establishes the selection/apply/validation flow.
  - US2 can start after US1's `DependencyService.plan` and graph interfaces stabilize, but is independently testable on the transitive fixture.
  - US3 depends on US1 and US2 because it reports their snapshots and chains.
  - US4 depends on US1 and US2 because it hardens selection, diffing, and validation.
  - US3 and US4 can run in parallel once US1 and US2 are complete.
- **Polish (Phase 7)**: Depends on all desired stories being complete.

### User Story Dependencies

- **US1 (P1)**: Starts after Foundational; no dependency on other stories.
- **US2 (P2)**: Starts after Foundational; reuses the graph/diff engine and US1's application path, but has its own fixture and test.
- **US3 (P3)**: Depends on US1 and US2 evidence; independently testable with stored fixtures.
- **US4 (P4)**: Depends on US1 and US2 behavior; independently testable with the negative fixtures.

### Within Each User Story

- Tests are written first and must fail.
- Models and parsers precede services.
- Services precede run-service integration.
- Core implementation precedes end-to-end validation.
- Complete one story before moving to the next priority.

---

## Parallel Execution Examples

### Setup

```text
Task: T003 Add lockfile settings to src/scm_agent/config.py
Task: T004 Create lockfile analyzer and test packages
Task: T005 Create the uv direct fixture
Task: T006 Create the Poetry direct fixture
Task: T007 Create the negative fixtures
```

### Foundational parsers

```text
Task: T013 Implement redaction in src/scm_agent/analyzers/lockfiles/redaction.py
Task: T014 Implement the graph builder in src/scm_agent/analyzers/lockfiles/graph.py
Task: T015 Implement the uv adapter in src/scm_agent/analyzers/lockfiles/uv.py
Task: T016 Implement the Poetry adapter in src/scm_agent/analyzers/lockfiles/poetry.py
Task: T019 Implement diff classification in src/scm_agent/analyzers/lockfiles/diff.py
Task: T020 Implement vulnerability evidence in src/scm_agent/analyzers/lockfiles/vulnerabilities.py
```

### User Story 1 tests

```text
Task: T022 Unit-test direct candidate selection
Task: T023 Contract-test detection and failure codes
Task: T024 Integration-test direct install-from-lockfile
Task: T025 End-to-end-test the direct-upgrade Draft PR
```

### User Stories 3 and 4 after US1 and US2

```text
Task: T048 Extend ReportService.build with dependency evidence
Task: T059 Implement lockfile churn guardrails
Task: T061 Enforce source and format preservation
Task: T064 Confirm scheduled and multi-repository parity
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational.
3. Complete Phase 3: User Story 1 (`T022`–`T033`).
4. **STOP and validate**: run the direct uv and Poetry fixtures end to end.
5. Demo the Draft PR flow if ready.

### Incremental Delivery

1. Setup + Foundational → lockfile engine ready.
2. US1 → direct upgrades → validate independently (MVP).
3. US2 → transitive security upgrades → validate independently.
4. US3 → reviewer evidence → validate independently.
5. US4 → safety policy → validate independently.
6. Polish → documentation, benchmarks, security, and full gates.

### Parallel Team Strategy

1. Team completes Setup and Foundational together.
2. Developer A: US1 direct upgrades.
3. Developer B: US2 transitive upgrades after the graph interfaces land.
4. Developers C and D: US3 reporting and US4 policy in parallel after US1 and US2.
5. Team completes Polish together.

---

## Notes

- `[P]` tasks touch different files and can run in parallel.
- `[Story]` labels map work to the acceptance scenarios in `spec.md`.
- Every task has an exact file path and is executable without extra context.
- Tests are mandatory under Constitution Principle II and must fail before implementation.
- Commit after each task or logical group using Conventional Commits.
- Stop at each checkpoint to validate the story independently.
