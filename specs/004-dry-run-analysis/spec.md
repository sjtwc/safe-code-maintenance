# Feature Specification: Dry-Run Analysis Mode

**Feature Branch**: `004-dry-run-analysis`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "Dry-run / analysis-only mode"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Analyze a Repository Without Creating a Pull Request (Priority: P1)

A maintainer starts a dry-run for a registered repository. The agent performs the normal analysis,
candidate selection, change generation, guardrail checks, and validation, but creates no branch,
push, fork, or Draft PR. The maintainer receives a report describing what the agent found and what
it would have proposed.

**Why this priority**: Dry-run is the safe way to evaluate the agent on a repository before
allowing it to create remote changes. It is also the primary onboarding and trust-building mode.

**Independent Test**: Start a dry-run on a fixture repository with an eligible maintenance change.
Confirm that a report is produced, validation results are included, and the upstream repository,
forks, branches, and pull requests are unchanged.

**Acceptance Scenarios**:

1. **Given** a registered repository and an eligible candidate, **When** a dry-run completes,
   **Then** a report is produced and no branch, commit, push, fork, or Draft PR is created.
2. **Given** no eligible candidate, **When** the dry-run completes, **Then** the report explains
   why and no remote changes occur.
3. **Given** the proposed change fails validation, **When** the dry-run completes, **Then** the
   report includes the failure and no PR is created.
4. **Given** the operator supplies read-only repository credentials, **When** a dry-run runs,
   **Then** the run succeeds without requiring write access.

---

### User Story 2 - Preview the Proposed Change and Its Evidence (Priority: P2)

The maintainer can inspect the proposed diff, changed files, risk assessment, validation results,
guardrail results, and a preview of the Draft PR body before deciding whether to run for real.

**Why this priority**: A dry-run is only useful if the reviewer can see exactly what would be
delivered and why.

**Independent Test**: Complete a dry-run and confirm the report contains the proposed diff, changed
files, risk, rationale, validation, guardrails, and a Draft PR body preview, clearly labeled as a
dry-run.

**Acceptance Scenarios**:

1. **Given** a completed dry-run, **When** the maintainer opens the report, **Then** it shows the
   selected candidate, proposed diff, changed files, risk, rationale, validation, and guardrails.
2. **Given** the report, **When** the maintainer reads the delivery preview, **Then** it is clearly
   labeled as a dry-run and contains no live PR link or delivered status.
3. **Given** the dry-run finishes, **When** the workspace is inspected, **Then** no local branch,
   remote, or orphan workspace remains beyond retained report artifacts.

---

### User Story 3 - Dry-Run Scheduled and Multi-Repository Work (Priority: P3)

An operator can use dry-run mode for scheduled and multi-repository batches. Each repository gets
its own analysis report, failures are isolated, and no Draft PRs are opened.

**Why this priority**: Teams need to evaluate a fleet before enabling real scheduled PR creation.

**Independent Test**: Run a dry-run batch over a group of repositories, including one failing
repository. Confirm that each repository has a report, the batch summary records outcomes, the
failing repository does not block others, and no PRs exist.

**Acceptance Scenarios**:

1. **Given** a dry-run schedule or batch with multiple repositories, **When** it runs, **Then** one
   analysis report is produced per repository and no Draft PRs are created.
2. **Given** one repository fails or is skipped, **When** the batch completes, **Then** the other
   repositories continue and the batch records the reason.
3. **Given** a dry-run batch, **When** the operator views the summary, **Then** it shows totals for
   analyzed, no-candidate, failed, skipped, and guardrail-blocked items.
4. **Given** a dry-run schedule occurrence, **When** it completes, **Then** the schedule's next
   occurrence advances normally and no real run is created.

---

### User Story 4 - Preserve Safety and Behavioral Parity (Priority: P4)

Dry-run uses the same analysis, guardrails, secret scanning, protected-path checks, and validation
as a real run. It is explicitly non-delivering and cannot be mistaken for human approval or a
completed PR.

**Why this priority**: A dry-run that behaves differently from a real run gives false confidence.
The mode must be a safe preview, not a parallel implementation.

**Independent Test**: Run the same fixture in dry-run and real mode and compare the selected
candidate, diff, guardrails, and validation. Confirm parity, except for remote delivery, and confirm
the dry-run creates no writes.

**Acceptance Scenarios**:

1. **Given** the same repository state and candidate, **When** dry-run and real mode run, **Then**
   both select the same candidate and produce the same proposed diff and validation outcome.
2. **Given** a change containing a secret or a protected-path modification, **When** dry-run
   evaluates it, **Then** the same guardrail block occurs and no remote writes happen.
3. **Given** a dry-run with write-capable credentials configured, **When** it runs, **Then** the
   agent still performs no branch, push, fork, or PR action.
4. **Given** a dry-run completion, **When** the audit trail is inspected, **Then** the mode, start,
   finish, and absence of remote side effects are recorded.
5. **Given** a dry-run report, **When** it is retained or exported, **Then** it contains no tokens,
   credentials, or private source URLs.

---

### Edge Cases

- The repository token is read-only.
- The repository already has an active run or an awaiting-human PR.
- No eligible candidate exists.
- Baseline checks fail before a change.
- The proposed change fails post-change checks.
- The model is unavailable during a bug-fix dry-run.
- A secret or protected path is detected.
- The repository has no discoverable checks.
- The proposed diff exceeds the normal scope limits.
- A scheduled or multi-repository dry-run includes an unsupported repository.
- Two dry-runs target the same repository at the same time.
- The workspace is interrupted or the host restarts.
- The report would contain sensitive values from logs or diffs.
- The operator expects a real PR but selected dry-run mode.
- A dry-run batch is larger than the configured concurrency.
- The repository has a lockfile-managed dependency change.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Users MUST be able to start an analysis-only run for a registered repository.
- **FR-002**: A dry-run MUST perform the same analysis, candidate ranking, change generation,
  guardrail evaluation, and validation as a real run.
- **FR-003**: A dry-run MUST NOT create or modify a branch, commit, push, fork, Draft PR, PR review,
  or upstream default-branch state.
- **FR-004**: A dry-run MUST NOT enable auto-merge, mark a PR ready for review, or perform any merge
  action.
- **FR-005**: A dry-run MUST work with read-only repository credentials and MUST NOT require write
  access.
- **FR-006**: Even when write-capable credentials are configured, a dry-run MUST perform no remote
  write action.
- **FR-007**: A dry-run MUST produce a report containing the candidates considered, the selected
  candidate, rationale, risk, proposed diff, changed files, validation results, guardrail results,
  duration, and a Draft PR body preview.
- **FR-008**: The report MUST be clearly labeled as a dry-run and MUST NOT contain a live PR URL or
  a delivered status.
- **FR-009**: A dry-run MUST clean up local branches, remotes, containers, and workspaces, retaining
  only report artifacts and audit records.
- **FR-010**: A dry-run MUST record its mode, start, finish, outcome, and confirmation that no remote
  side effects occurred in the audit trail.
- **FR-011**: A dry-run MUST preserve secrets handling: no tokens, credentials, private source URLs,
  or sensitive values may appear in reports, logs, or artifacts.
- **FR-012**: A dry-run MUST apply the same guardrails for scope, protected paths, and secret
  scanning as a real run.
- **FR-013**: A dry-run MUST distinguish outcomes such as analysis completed, no candidate,
  validation failed, guardrail blocked, unsupported repository, and execution error.
- **FR-014**: A dry-run MUST respect the existing per-repository concurrency lock.
- **FR-015**: Dry-run MUST be available for manual runs, scheduled runs, and multi-repository
  batches.
- **FR-016**: A dry-run batch MUST produce one report per repository, isolate failures, and produce
  a batch summary with analyzed, no-candidate, failed, skipped, and guardrail-blocked counts.
- **FR-017**: A scheduled dry-run occurrence MUST advance the schedule's next occurrence normally
  and MUST NOT create a real run or Draft PR.
- **FR-018**: A dry-run MUST NOT count as human approval and MUST NOT authorize a later delivery
  automatically.
- **FR-019**: A real run MUST be required to create a branch, push, and open a Draft PR.
- **FR-020**: A dry-run MUST be deterministic for the same repository state, candidate, and
  configuration, apart from external model variability.
- **FR-021**: If the repository is unsupported, unauthorized, or has no discoverable checks, the
  dry-run MUST report an actionable reason and create no remote changes.
- **FR-022**: A dry-run report MUST be retained under the existing artifact retention policy.
- **FR-023**: A dry-run MUST expose the PR body preview without actually creating a PR.
- **FR-024**: A dry-run of a lockfile-aware dependency upgrade MUST use the same lockfile
  validation and safety policy as a real run.
- **FR-025**: If the dry-run is interrupted, the system MUST record the interruption and leave no
  remote side effects.

### Key Entities *(include if feature involves data)*

- **Dry-Run Request**: The repository, mode, goal, operator, and start time for an analysis-only
  run.
- **Analysis Report**: The reviewer-facing result, including candidates, selected change, diff,
  risk, guardrails, validation, duration, and delivery preview.
- **Proposed Diff**: The change that would have been committed and delivered.
- **Validation Result**: The baseline and post-change check results from the sandbox.
- **Guardrail Result**: Scope, protected-path, and secret-scan outcomes.
- **Delivery Preview**: The PR title, body, branch name, and target branch that would be used, with
  no live PR link.
- **Dry-Run Batch**: A scheduled or multi-repository analysis-only batch and its per-repository
  reports.
- **Audit Event**: A timestamped record of the dry-run mode, outcome, and no-side-effect
  confirmation.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of dry-runs produce a report and zero remote writes, branches, forks, or Draft
  PRs.
- **SC-002**: 95% of dry-runs on repositories under 50,000 lines complete within the existing
  15-minute target.
- **SC-003**: 100% of dry-run reports include candidates, selected change, diff, risk, validation,
  guardrails, and a delivery preview.
- **SC-004**: Zero dry-runs are presented to users as a real Draft PR or completed delivery.
- **SC-005**: In a parity sample of 20 fixtures, dry-run and real mode select the same candidate and
  produce the same proposed diff and validation outcome in 100% of cases.
- **SC-006**: In a sample of 20 dry-run reports, at least 90% of maintainers judge the report
  sufficient to decide whether to run for real.
- **SC-007**: 100% of dry-runs succeed with read-only repository credentials and require no write
  permission.
- **SC-008**: Zero local branches, remotes, containers, or workspaces remain after dry-run cleanup.
- **SC-009**: 100% of unsupported, unauthorized, or no-candidate dry-runs report an actionable
  reason.
- **SC-010**: A dry-run batch of 50 repositories produces 50 per-repository reports and zero Draft
  PRs.
- **SC-011**: Zero tokens, credentials, or private source URLs appear in dry-run reports, logs, or
  artifacts.

## Assumptions

- Dry-run still reads the repository and executes validation in the sandbox; it requires read access
  but not write access.
- Dry-run may invoke the model for bug-fix proposals, so it has the same model cost as a real run
  minus delivery.
- The existing per-repository concurrency lock applies to dry-runs.
- Dry-run mode is available for manual, scheduled, and multi-repository runs.
- Reports and audit records use the existing retention policy.
- The delivery preview is illustrative only; no PR is created.
- Dry-run does not imply approval; a human must explicitly start a real run to deliver.
- Same analysis, guardrails, secret scanning, and validation behavior as real mode is required.
- Reports and artifacts are scanned and redacted before retention.
- Repositories remain within the existing supported scope and authorization model.
- A scheduled dry-run occurrence still advances the schedule; it simply does not deliver.
- Existing Draft-PR-only delivery and human-merge guarantees are unchanged for real runs.
