# Feature Specification: Onboarding Diagnostics Mode

**Feature Branch**: `005-onboarding-diagnostics`

**Created**: 2026-12-07

**Status**: Draft

**Input**: User description: "onboarding diagnostics mode"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Assess a Repository Before Onboarding (Priority: P1)

A maintainer wants to know whether a repository is a good fit for the agent before registering it
or scheduling work. They request a readiness assessment for a repository. The system performs a
read-only evaluation and returns an overall status of ready, ready with warnings, or blocked, with
the checks it ran and the reasons for each result. No remote or repository state is changed.

**Why this priority**: Onboarding failures are the most expensive failures to discover late.
A read-only preflight lets maintainers decide whether to onboard without risking any state.

**Independent Test**: Run an assessment for an unregistered repository. Confirm that a readiness
report is produced, the repository does not appear in the registered list afterwards, and no
branch, commit, push, fork, pull request, or configuration change exists.

**Acceptance Scenarios**:

1. **Given** an unregistered repository with read access, **When** a readiness assessment is
   requested, **Then** the system returns a report with an overall status and per-check results
   without registering the repository or changing any remote state.
2. **Given** a repository with an eligible maintenance setup and discoverable checks, **When** the
   assessment completes, **Then** the overall status is ready and every check has a pass result.
3. **Given** a repository that is missing checks or uses an unsupported setup, **When** the
   assessment completes, **Then** the overall status is blocked and the report names the failing
   check and the next action.
4. **Given** a repository with only non-blocking concerns, **When** the assessment completes,
   **Then** the overall status is ready with warnings and the warnings are listed.

---

### User Story 2 - Understand Why a Repository Is Blocked (Priority: P2)

A maintainer receives a blocked result and needs to know exactly what to fix. The report explains
each finding, distinguishes blocking failures from warnings and informational notes, and gives
actionable remediation for every non-pass result. The same information is available in a
human-readable form and a machine-readable form.

**Why this priority**: A status without a reason is not actionable. Onboarding succeeds only when
the maintainer can move a repository from blocked to ready without guessing.

**Independent Test**: Run an assessment against fixtures that fail access, checks, dependency
setup, and secret scanning. Confirm each failure has an actionable reason and remediation, and
that the machine-readable result exposes stable check identities.

**Acceptance Scenarios**:

1. **Given** a blocked assessment, **When** the maintainer reads the report, **Then** every
   blocking finding includes a reason and a concrete next action.
2. **Given** a blocking finding, **When** the machine-readable result is inspected, **Then** it
   includes a stable check identifier, severity, reason, and remediation.
3. **Given** a repository with both warnings and blocking failures, **When** the report is
   rendered, **Then** warnings do not hide the blocking failures and the overall status is
   blocked.

---

### User Story 3 - Assess a Group of Repositories (Priority: P3)

An operator wants to evaluate a fleet before enabling scheduled runs. They request a readiness
assessment for an existing group. Each repository receives its own result, failures are isolated,
and the summary reports totals for ready, ready-with-warnings, blocked, and unavailable
repositories.

**Why this priority**: Teams need fleet-level confidence before enabling schedules or real
delivery, and one bad repository must not hide the state of the others.

**Independent Test**: Run a group assessment that includes a ready repository, a blocked
repository, and a missing or unauthorized repository. Confirm three independent results, an
accurate summary, and no repository or remote changes.

**Acceptance Scenarios**:

1. **Given** a group of repositories, **When** a fleet assessment runs, **Then** each repository
   has its own result and the summary totals match the individual results.
2. **Given** one repository that is missing, inactive, or unauthorized, **When** the fleet
   assessment completes, **Then** the other repositories are still assessed and the failed
   repository is reported as unavailable with a reason.
3. **Given** a fleet assessment, **When** the summary is viewed, **Then** it shows ready,
   ready-with-warnings, blocked, and unavailable counts.

---

### User Story 4 - Preserve Read-Only Safety and Consistency (Priority: P4)

The assessment is explicitly read-only. It cannot register repositories, create forks, write
branches, push, open pull requests, change configuration, or run repository code. It applies the
same access, scope, protected-path, secret-handling, and dependency-consistency rules as real
runs, so a ready result means the repository is ready under the same policy.

**Why this priority**: A diagnostic that changes state or applies different rules would create
false confidence and new risk. Read-only safety is what makes preflight usable before onboarding.

**Independent Test**: Request an assessment with write-capable credentials and confirm no remote
or local write occurs. Repeat with a repository containing a secret or protected path and confirm
the same blocking policy as a real run.

**Acceptance Scenarios**:

1. **Given** write-capable credentials, **When** an assessment runs, **Then** no fork, branch,
   commit, push, pull request, review, or configuration change occurs.
2. **Given** a repository containing a secret or a protected-path concern, **When** the assessment
   runs, **Then** the same policy outcome as a real run is reported and no writes occur.
3. **Given** a completed assessment, **When** the audit trail is inspected, **Then** it records
   the mode, start, finish, overall status, and confirmation of no side effects.
4. **Given** a retained or exported report, **When** it is inspected, **Then** it contains no
   tokens, credentials, or private source URLs.

---

### Edge Cases

- The repository does not exist, is private without access, or the credentials are invalid.
- The repository is unregistered, already registered, or registered but inactive.
- The repository has no discoverable checks or no configured check commands.
- The repository has multiple lockfiles, mixed dependency managers, or an inconsistent manifest and lockfile.
- The repository exceeds the existing size or line-count scope.
- The repository is currently running, has an open Draft PR, or already has an agent branch.
- The baseline contains a secret or a protected-path concern.
- The required model or runtime configuration is missing or invalid.
- A group contains a missing, inactive, or unauthorized repository.
- The network times out or an external service is rate-limited during the assessment.
- A write-capable token is configured.
- The assessment is interrupted before completion.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Users MUST be able to request a readiness assessment for a repository by identity
  without registering it first.
- **FR-002**: A readiness assessment MUST be read-only and MUST NOT create or modify a
  registration, fork, branch, commit, push, pull request, review, configuration value, or
  upstream default-branch state.
- **FR-003**: A readiness assessment MUST evaluate repository access and default-branch
  availability.
- **FR-004**: A readiness assessment MUST evaluate whether the repository is already registered,
  active, or currently running.
- **FR-005**: A readiness assessment MUST evaluate whether an open Draft PR or an existing agent
  branch would conflict with future work.
- **FR-006**: A readiness assessment MUST evaluate repository size against the existing supported
  scope.
- **FR-007**: A readiness assessment MUST evaluate whether checks are discoverable and whether
  configured check commands are present.
- **FR-008**: A readiness assessment MUST detect supported dependency management and lockfiles and
  MUST verify manifest/lockfile consistency without modifying either file.
- **FR-009**: A readiness assessment MUST evaluate protected-path and baseline secret-scan
  concerns using the same policy as a real run.
- **FR-010**: A readiness assessment MUST evaluate whether required model and runtime
  configuration is available.
- **FR-011**: Each check MUST produce a stable identifier, severity, status, reason, and
  remediation guidance when not passing.
- **FR-012**: The overall result MUST be one of ready, ready with warnings, blocked, or
  unavailable.
- **FR-013**: Users MUST be able to view the result in both a human-readable and a
  machine-readable form.
- **FR-014**: The result MUST distinguish ready, warning, blocked, and unavailable outcomes in a
  way that supports automation.
- **FR-015**: A readiness assessment MUST work with read-only repository credentials and MUST NOT
  require write access.
- **FR-016**: Even when write-capable credentials are configured, a readiness assessment MUST
  perform no write action.
- **FR-017**: Users MUST be able to assess an existing group of repositories in one request.
- **FR-018**: A fleet assessment MUST produce one independent result per repository and MUST
  isolate failures so one repository cannot prevent the others from being assessed.
- **FR-019**: A fleet assessment MUST produce a summary with ready, ready-with-warnings, blocked,
  and unavailable totals.
- **FR-020**: A readiness assessment MUST NOT run repository code or replace the full analysis and
  sandbox validation performed by a dry-run or real run.
- **FR-021**: The result MUST clearly state that it is a preflight assessment and does not
  guarantee that a subsequent run will select a candidate or pass validation.
- **FR-022**: A readiness assessment MUST redact tokens, credentials, and private source URLs from
  all output and from any retained report.
- **FR-023**: A readiness assessment MUST record mode, start, finish, overall status, and absence
  of side effects in the audit trail.
- **FR-024**: A readiness assessment MUST be deterministic for the same repository state,
  configuration, and external service responses, apart from external service variability.
- **FR-025**: A readiness assessment MUST complete within a bounded time and MUST report
  timeouts or rate limits as unavailable or blocked with an actionable reason.
- **FR-026**: A readiness assessment MUST be repeatable after a maintainer fixes a finding, with
  the new result reflecting the updated repository state.
- **FR-027**: A readiness assessment MUST identify the exact findings that block onboarding and
  the order in which they should be addressed.
- **FR-028**: A readiness assessment MUST NOT count as approval or authorization to deliver a
  change.

### Key Entities *(include if feature involves data)*

- **Diagnostic Request**: The repository or group identity, optional goal, optional check
  commands, requester, and start time for a read-only readiness assessment.
- **Diagnostic Check**: A named readiness criterion with a stable identifier, severity, status,
  reason, and remediation guidance.
- **Diagnostic Finding**: The result of one check for one repository, including whether it blocks
  onboarding.
- **Repository Readiness Report**: The per-repository result with overall status, individual
  checks, summary, duration, and the explicit preflight caveat.
- **Fleet Readiness Summary**: The group-level result with per-repository reports and ready,
  warning, blocked, and unavailable totals.
- **Diagnostic Audit Event**: A timestamped record of the assessment mode, start, finish, overall
  status, and confirmation that no side effects occurred.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of readiness assessments produce zero remote writes, branches, commits,
  pushes, forks, pull requests, or configuration changes.
- **SC-002**: 95% of readiness assessments for repositories under 50,000 lines complete within
  60 seconds.
- **SC-003**: 100% of blocked results include an actionable reason and remediation for every
  blocking finding.
- **SC-004**: A fleet assessment of 50 repositories produces 50 independent per-repository results
  and isolates failures.
- **SC-005**: At least 90% of maintainers can decide whether to onboard a repository from the
  report alone without asking for additional context.
- **SC-006**: Zero tokens, credentials, or private source URLs appear in diagnostic reports, logs,
  or retained artifacts.
- **SC-007**: 100% of unregistered repositories with read access can be assessed without being
  registered as a side effect.
- **SC-008**: 100% of results distinguish ready, ready-with-warnings, blocked, and unavailable
  outcomes.
- **SC-009**: 95% of first-time users identify the next action from a blocked report in under two
  minutes.
- **SC-010**: Zero readiness assessments are presented as approval, a completed run, or a
  guarantee that a subsequent change will pass.

## Assumptions

- Read access to the repository is sufficient; write access is never required.
- The assessment is a lightweight preflight and does not run the full sandbox validation that a
  dry-run performs.
- Existing check discovery, repository scope, protected-path policy, secret scanning, and
  dependency-management detection are reused.
- Registrations, groups, schedules, and repository scope remain within the existing supported
  model.
- A repository may be assessed before or after registration; the result records the registration
  state but does not change it.
- Fleet assessments operate on existing repository groups.
- Reports and audit records follow the existing retention policy.
- The assessment does not imply approval and does not authorize a later delivery.
- Network access to the repository host is available, and external rate limits may affect
  completion time.
- Repositories remain within the existing single-repository scope; monorepos and mixed managers
  remain out of scope for version 1.

## Dependencies

- The readiness assessment depends on the existing repository access, check discovery, dependency
  detection, guardrail, secret-scanning, and report-retention behavior.
- The result must stay consistent with the policy used by manual, scheduled, multi-repository, and
  dry-run execution.
