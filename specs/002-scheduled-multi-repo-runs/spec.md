# Feature Specification: Scheduled Multi-Repository Runs

**Feature Branch**: `002-scheduled-multi-repo-runs`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "Scheduled + multi-repo runs"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Schedule Recurring Maintenance for a Repository (Priority: P1)

A maintainer registers a repository and creates a recurring maintenance schedule. At each due
occurrence, the system starts a maintenance run automatically, without a manual trigger. The run
uses the existing analysis, validation, and Draft PR workflow. The maintainer can pause or resume
the schedule at any time.

**Why this priority**: Recurring maintenance is the core value of scheduling. It removes the need
to remember to start runs and makes safe maintenance part of normal operations.

**Independent Test**: Create a schedule for a registered repository that is due shortly, confirm
that a run starts automatically and opens a Draft PR, confirm the upstream default branch is
unchanged, then pause the schedule and confirm the next occurrence is skipped.

**Acceptance Scenarios**:

1. **Given** a registered repository and an enabled recurring schedule, **When** an occurrence is
   due, **Then** a maintenance run starts automatically.
2. **Given** a paused schedule, **When** an occurrence is due, **Then** no run starts and the
   occurrence is recorded as skipped with a reason.
3. **Given** a scheduled run that completes its proposal, **When** the run ends, **Then** it stops
   at a Draft PR and performs no merge, auto-merge, or ready-for-review action.
4. **Given** a schedule configured in a local timezone with daylight-saving transitions, **When**
   the clock changes, **Then** the next occurrence remains at the configured local time.

---

### User Story 2 - Run One Schedule Across Multiple Repositories (Priority: P2)

A maintainer creates an explicit group of repositories and attaches a schedule to the group. At
each occurrence, the system creates one independent run per eligible repository. Each repository
gets its own branch and Draft PR. A failure or skip in one repository does not prevent the others
from completing.

**Why this priority**: Multi-repository maintenance is the operational scaling step. It turns
scheduling from per-repository bookkeeping into a single fleet-level action.

**Independent Test**: Schedule a group of three repositories where one is unsupported or
inaccessible. Confirm that the batch creates independent runs for the eligible repositories, each
with its own Draft PR, records a skip or failure for the third, and leaves all upstream default
branches unchanged.

**Acceptance Scenarios**:

1. **Given** a schedule scoped to a group of N repositories, **When** the occurrence is due,
   **Then** a batch is created with one item per repository in scope.
2. **Given** one repository fails or is inaccessible, **When** the batch runs, **Then** the
   remaining repositories continue and the failed repository records an actionable reason.
3. **Given** a repository with an active run, an open Draft PR, or a run awaiting human review,
   **When** the batch reaches that repository, **Then** it is skipped with a reason and the other
   repositories continue.
4. **Given** a group containing the same repository more than once, **When** the batch runs,
   **Then** that repository is processed once.
5. **Given** a batch larger than the configured concurrency, **When** it runs, **Then** the
   remaining repositories are queued or deferred with a visible status and none are silently
   dropped.

---

### User Story 3 - Observe and Control Scheduled Batches (Priority: P3)

An operator can see schedules, upcoming occurrences, recent batches, per-repository outcomes,
Draft PR links, and skip or failure reasons. The operator can pause, resume, or delete schedules,
trigger a schedule immediately, and cancel a batch or an individual repository item.

**Why this priority**: Unattended operation is only trusted when operators can see what happened
and intervene quickly.

**Independent Test**: After a batch completes, confirm that the operator can see the batch summary
and each repository result; pause and resume a schedule and confirm the next occurrence changes;
cancel a queued repository item and confirm the cancellation is recorded.

**Acceptance Scenarios**:

1. **Given** existing schedules, **When** the operator lists them, **Then** each shows recurrence,
   timezone, scope, enabled state, next occurrence, and last outcome.
2. **Given** a completed batch, **When** the operator views it, **Then** it shows totals for
   succeeded, failed, skipped, cancelled, and awaiting-human items, with Draft PR links.
3. **Given** a paused schedule, **When** the operator resumes it, **Then** future occurrences are
   scheduled again and the change is recorded.
4. **Given** a batch in progress, **When** the operator cancels the batch or an item, **Then** the
   affected work stops or is marked cancelled, and the actor and time are recorded.
5. **Given** a skipped or failed repository, **When** the operator views the item, **Then** the
   reason is visible and actionable.

---

### User Story 4 - Unattended Safety and Fairness (Priority: P4)

Scheduled runs preserve every existing safety guarantee. They use the same guardrails, no-merge
gate, repository authorization, and per-repository concurrency rules. Overlapping schedules,
duplicate repositories, downtime, and rate limits are handled deterministically and audited.

**Why this priority**: Unattended execution increases the blast radius of mistakes. Safety and
fairness must be explicit, not implied by the manual workflow.

**Independent Test**: Create overlapping schedules for the same repository, simulate a repository
awaiting human review, and simulate downtime across an occurrence. Confirm that only one run is
active, duplicates are skipped with reasons, no merge occurs, and the missed occurrence is handled
by a documented policy.

**Acceptance Scenarios**:

1. **Given** two schedules that target the same repository at the same time, **When** both
   occurrences are due, **Then** only one run is active for that repository and the other is
   skipped or queued with a reason.
2. **Given** a repository awaiting human review on a previous Draft PR, **When** a scheduled run
   reaches it, **Then** the repository is skipped with a reason.
3. **Given** a schedule that includes a repository the operator is not authorized to access,
   **When** the batch runs, **Then** that item fails with an actionable reason and the rest of the
   batch continues.
4. **Given** system downtime across a scheduled occurrence, **When** the system recovers, **Then**
   the occurrence is either run once within a grace window or skipped with a reason, and no
   duplicate runs are created.
5. **Given** any scheduled run, **When** it reaches delivery, **Then** it creates at most one Draft
   PR, never merges, and applies the same guardrails as a manual run.

---

### Edge Cases

- A schedule becomes due while the previous occurrence of the same schedule is still running.
- Two different schedules target the same repository at the same time.
- A repository appears in multiple groups or twice in the same group.
- A repository is archived, deleted, renamed, or has expired credentials.
- A repository is unsupported because it has no discoverable checks or forking is disabled.
- A repository already has an open Draft PR from a previous scheduled run.
- A batch is larger than the configured concurrency or rate limits are exhausted.
- The system is down across one or more occurrences.
- A schedule is paused or deleted while a batch is in progress.
- An operator manually starts a run while a scheduled batch is running.
- A schedule spans a daylight-saving transition.
- A batch item is cancelled while it is running.
- All repositories in a batch fail or are skipped.
- A schedule's group is edited between occurrences.
- The operator's clock or timezone changes.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Operators MUST be able to create recurring schedules for a registered repository or
  an explicit group of registered repositories.
- **FR-002**: A schedule MUST define a recurrence (daily, weekly, or a custom interval of at least
  one hour), a timezone, a scope, and an enabled or paused state.
- **FR-003**: The system MUST compute the next occurrence in the schedule's timezone and MUST
  handle daylight-saving transitions without changing the configured local time.
- **FR-004**: At each due occurrence, the system MUST create exactly one scheduled batch for that
  schedule.
- **FR-005**: A scheduled batch MUST create one independent maintenance run per eligible
  repository in scope.
- **FR-006**: Each repository run MUST use the existing maintenance workflow and MUST create at
  most one Draft PR for that repository.
- **FR-007**: A failure, skip, or cancellation in one repository MUST NOT prevent other
  repositories in the batch from running.
- **FR-008**: A repository MUST be skipped with a reason when it already has an active run, an open
  Draft PR, or a run awaiting human review.
- **FR-009**: Duplicate repositories in a group MUST be processed once per batch.
- **FR-010**: A batch MUST respect the configured global concurrency limit and MUST queue or defer
  remaining repositories with a visible status; no repository may be silently dropped.
- **FR-011**: Overlapping occurrences of the same schedule MUST NOT run concurrently; the later
  occurrence MUST be skipped or queued with a reason.
- **FR-012**: Pausing a schedule MUST prevent future batches; resuming it MUST restore future
  occurrences. An in-flight batch MUST continue unless explicitly cancelled.
- **FR-013**: Deleting a schedule MUST prevent future batches and MUST preserve the history of
  completed batches.
- **FR-014**: Operators MUST be able to cancel a batch or an individual repository item, and the
  cancellation MUST record the actor, time, and reason.
- **FR-015**: Operators MUST be able to trigger a schedule immediately without waiting for the next
  occurrence; the manual trigger MUST use the same safeguards and MUST be recorded as manual.
- **FR-016**: Operators MUST be able to view schedules, recurrence, timezone, scope, state, next
  occurrence, last outcome, recent batches, per-repository results, and Draft PR links.
- **FR-017**: Every skipped, failed, cancelled, or deferred item MUST have an actionable reason.
- **FR-018**: When an occurrence is missed because the system was unavailable, the system MUST run
  it once within a configurable grace window or skip it with a reason, and MUST NOT create
  duplicate runs.
- **FR-019**: Scheduled runs MUST preserve the no-merge, no-auto-merge, no-ready-for-review, and
  human-approval guarantees.
- **FR-020**: Schedules MUST NOT grant repository access; only repositories already registered and
  authorized by the operator may be included.
- **FR-021**: The system MUST record audit events for schedule creation, edits, pause, resume,
  deletion, batch start and finish, item outcomes, cancellations, and manual triggers.
- **FR-022**: A batch view MUST show counts for succeeded, failed, skipped, cancelled, queued, and
  awaiting-human items, plus links to each Draft PR.
- **FR-023**: Manual and scheduled runs MUST share the existing per-repository concurrency lock.
- **FR-024**: A scheduled occurrence MUST be idempotent per repository; retries or duplicate
  deliveries MUST NOT create duplicate runs or Draft PRs.
- **FR-025**: Unsupported, inaccessible, archived, or deleted repositories MUST be recorded as
  failed or skipped with a reason, and MUST NOT block the rest of the batch.
- **FR-026**: New schedules MUST start paused and require explicit enablement.
- **FR-027**: Edits to a repository group MUST apply to future batches and MUST NOT alter an
  in-flight batch.
- **FR-028**: The system MUST enforce configurable batch size and concurrency limits; version 1
  MUST support at least 50 repositories per batch and 4 concurrent runs.
- **FR-029**: Schedule history and batch records MUST follow the project's existing retention
  policy.
- **FR-030**: If a scheduled batch finds no eligible repository, it MUST complete as an empty batch
  with a reason and MUST NOT create Draft PRs.

### Key Entities *(include if feature involves data)*

- **Schedule**: A recurring maintenance definition; includes recurrence, timezone, scope, enabled
  state, next occurrence, last batch, and the operator who created or last changed it.
- **Repository Group**: An explicit named set of registered repositories with an associated
  guardrail policy.
- **Scheduled Batch**: One occurrence of a schedule; includes the schedule, occurrence time,
  start and finish times, status, and aggregate counts.
- **Batch Item**: One repository's participation in a batch; includes the repository, resulting
  run, status, reason, and Draft PR link.
- **Maintenance Run**: The existing single-repository run, unchanged in behavior.
- **Guardrail Policy**: The existing scope, protected-path, and secret-scan policy applied to each
  run.
- **Audit Event**: A timestamped record of schedule, batch, and item actions by an operator or the
  system.
- **Operator**: The maintainer who creates schedules, groups, and cancellations.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 95% of scheduled batches start within 5 minutes of their due time.
- **SC-002**: 100% of batches produce a per-repository result (run, skip, failure, cancellation, or
  deferral) for every repository in scope.
- **SC-003**: A failure in one repository does not prevent other repositories in the batch from
  completing in 100% of batches.
- **SC-004**: There are zero duplicate concurrent runs per repository and zero duplicate Draft PRs
  caused by overlapping schedules.
- **SC-005**: 100% of scheduled runs preserve the no-merge and guardrail guarantees; zero
  scheduled runs auto-merge or bypass guardrails.
- **SC-006**: 100% of skipped, failed, cancelled, or deferred items display an actionable reason.
- **SC-007**: Operators can determine a batch's status and per-repository outcomes within 1 minute
  of completion.
- **SC-008**: 90% of operators can configure a recurring multi-repository schedule in under 5
  minutes.
- **SC-009**: Pause and resume changes take effect before the next occurrence in 100% of cases.
- **SC-010**: 100% of missed occurrences are handled deterministically: run once within the grace
  window or skipped with a reason.
- **SC-011**: The system supports 50 repositories per batch with 4 concurrent runs without dropping
  any repository.
- **SC-012**: 95% of eligible scheduled repository runs produce a Draft PR within the existing
  15-minute target.
- **SC-013**: Zero scheduled runs merge, enable auto-merge, mark a PR ready for review, or write to
  an upstream default branch.

## Assumptions

- Multi-repository runs use explicit operator-defined groups; organization-wide or automatic
  repository discovery is out of scope for version 1.
- Each repository receives its own independent run, branch, and Draft PR; a single cross-repository
  PR is out of scope.
- Schedule management is available through the project's operator-facing interface; a graphical
  dashboard is out of scope for version 1.
- The default timezone is UTC unless the operator configures another timezone.
- Existing per-repository safety, credentials, guardrails, and human-approval rules remain
  unchanged.
- One active run per repository is allowed; scheduled runs skip repositories with an active run,
  open Draft PR, or run awaiting human review.
- The batch concurrency limit defaults to the existing global cap of 4 and is configurable; 50
  repositories per batch is the version 1 supported limit.
- The minimum schedule interval is one hour.
- New schedules start paused and require explicit enablement.
- A missed occurrence is run once if it is within a default one-hour grace window; otherwise it is
  skipped with a reason.
- Pausing or deleting a schedule does not stop an in-flight batch; operators must cancel the batch
  explicitly.
- Notifications, chat integrations, and external dashboards are out of scope for version 1.
- Schedules do not create repository connections; repositories must already be registered and
  authorized.
- Human reviewers remain responsible for merging; scheduled runs never merge.
- Schedule and batch records follow the existing 90-day retention default, configurable by the
  operator.
