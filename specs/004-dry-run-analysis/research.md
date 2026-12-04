# Phase 0 Research: Dry-Run Analysis Mode

**Feature**: `004-dry-run-analysis`
**Date**: 2026-12-05

No unresolved `NEEDS CLARIFICATION` items remain. The decisions below resolve the technical
context and record the alternatives considered.

## 1. Mode as a first-class run attribute

**Decision**: Add `RunMode` (`real`, `dry_run`) to `MaintenanceRun`, persisted as
`runs.mode`, defaulting to `real`. Every run, including scheduled and batch runs, carries an
explicit mode.

**Rationale**: A run attribute keeps one pipeline and one set of records. It is visible in status,
reports, audit, and batch summaries without a parallel command family or duplicate tables.

**Alternatives considered**:
- **A separate `dry-run` CLI subsystem**: duplicates orchestration and drifts from real runs.
- **Environment-variable global mode**: invisible per run and unsafe for mixed batches.
- **A boolean without a stored mode**: loses auditability and report labeling.

## 2. Same pipeline, different terminal stage

**Decision**: Dry-run executes the existing access check, workspace preparation, analysis, baseline
validation, change generation, guardrail review, and post-change validation. The graph routes to a
new `dry_run_report` terminal stage instead of `create_draft_pr`.

**Rationale**: FR-002 and US4 require behavioral parity. Reusing the same stages is the only way to
guarantee that the selected candidate, diff, guardrails, and validation match a real run.

**Alternatives considered**:
- **A separate analysis service**: high drift risk and duplicate tests.
- **Run the real pipeline then cancel before delivery**: leaves a window for accidental writes.
- **Skip validation in dry-run**: gives false confidence and violates parity.

## 3. Outcome and status modeling

**Decision**: A dry-run ends in `RunStatus.COMPLETED` with `analysis_outcome` set to one of
`analysis_completed`, `no_candidate`, `validation_failed`, `guardrail_blocked`,
`unsupported_repository`, `execution_error`, or `interrupted`. Execution failures still use
`RunStatus.FAILED` with `analysis_outcome = execution_error`; the report remains available.

**Rationale**: `COMPLETED` keeps batch and schedule logic simple while `analysis_outcome`
distinguishes the analysis result. No new terminal status is needed, and real-run outcomes remain
untouched.

**Alternatives considered**:
- **Reuse `ABANDONED` for no-candidate dry-runs**: conflates cancellation with a valid analysis.
- **Add many terminal statuses**: expands every status switch and batch mapping.
- **Store the outcome only in artifacts**: not queryable and fragile for reports.

## 4. State-machine transition

**Decision**: Add a `dry_run.completed` event from `ANALYZING`, `CHANGE_PREPARED`, and
`VALIDATING` to `COMPLETED`, guarded by the run mode. Real runs keep `validation.passed` →
`DRAFT_PR_CREATED`.

**Rationale**: The transition is explicit and testable. A single event covers no-candidate,
guardrail-blocked, and validation-failed dry-runs without weakening real-run transitions.

**Alternatives considered**:
- **Bypass the state machine for dry-run**: loses transition validation and audit consistency.
- **Force every dry-run through `DRAFT_PR_CREATED`**: semantically false and risks delivery logic.

## 5. Access check without fork or sync

**Decision**: `stage_validate_access` verifies repository access for both modes. Dry-run skips
`ensure_fork` and `sync_fork`; real runs keep the existing fork requirement. The existing refusal
when the bot can push directly to upstream remains.

**Rationale**: Dry-run must work with read-only credentials and perform no remote writes. Fork
creation and synchronization are writes and are unnecessary for analysis.

**Alternatives considered**:
- **Always ensure a fork**: fails with read-only credentials and violates FR-003.
- **Skip access verification entirely**: hides authorization failures until later.

## 6. Workspace strategy: local clone, no branch or commit

**Decision**: Dry-run clones the repository into a temporary workspace, keeps the clone on the
base commit, applies changes to the working tree, and computes the diff against the base SHA. It
does not create a branch, commit, or push. The proposed branch name is recorded only in the
delivery preview and change set.

**Rationale**: The sandbox needs a working tree to generate and validate the change. Avoiding a
branch and commit satisfies FR-003 and FR-009 while preserving diff fidelity.

**Alternatives considered**:
- **Create a temporary local branch**: workable but violates the strict reading of “no branch” and
  requires extra cleanup.
- **Use a detached worktree**: more complex than a plain clone for no functional gain.
- **Apply the diff in memory**: cannot run repository checks.

## 7. Defense-in-depth remote write guard

**Decision**: Wrap `RepositoryHost` in a `RemoteWriteGuard` for dry-runs. The guard allows read
methods and raises `DryRunViolationError` on `ensure_fork`, `sync_fork`,
`create_draft_pull_request`, `update_pull_request_body`, and `delete_branch`. Add
`GitWorkspace(read_only=True)`, which raises on `create_branch`, `commit`, `push`, and remote
mutation.

**Rationale**: Pipeline discipline is necessary but not sufficient for a safety feature. A guard
turns an accidental future call into a deterministic failure with an audit record.

**Alternatives considered**:
- **Rely on the graph alone**: a future refactor could reintroduce a write.
- **Revoke credentials for dry-run**: the same credentials may be needed for private reads, and
  operators may configure write-capable tokens.
- **Mock the host in production**: not viable.

## 8. Delivery preview and report persistence

**Decision**: Persist a `dry_run_reports` row per run with the outcome, delivery preview JSON
(title, body, proposed branch, base branch), and a redacted report JSON. Also write a
`dry-run-report.md` artifact. The preview is built from the same candidate, change set, and
validation data used by a real Draft PR, prefixed with a clear dry-run banner and containing no
live PR URL.

**Rationale**: A structured row makes reports queryable and lets `run report` work after the
workspace is deleted. The artifact supports export and human review.

**Alternatives considered**:
- **Recompute the report from records each time**: possible but cannot retain the exact preview and
  duration without extra fields.
- **Store only an artifact**: not queryable and brittle for batch summaries.
- **Store the full diff in SQLite**: unbounded growth; keep the diff as a redacted artifact.

## 9. Cleanup guarantees

**Decision**: The dry-run terminal stage runs in a `finally`-style path that always cleans the
workspace and sandbox, including on validation failure, guardrail block, and deadline. Cleanup
removes the workspace directory, local clone, containers, and any local branch. Only report
artifacts and audit/domain records remain.

**Rationale**: FR-009 and SC-008 require no orphan workspaces, remotes, branches, or containers.

**Alternatives considered**:
- **Keep the workspace for debugging**: leaks disk and violates the spec; artifacts are sufficient.
- **Cleanup only on success**: leaves failed dry-runs behind.

## 10. CLI contract

**Decision**: Add `--mode {real,dry_run}` to `run start`, with `--dry-run` as a convenience alias.
`run status`, `run list`, and `run report` include mode and analysis outcome. `run report` clearly
labels dry-run reports and never prints a live PR URL or delivered status.

**Rationale**: One option name is consistent across commands, and the alias matches operator
expectations.

**Alternatives considered**:
- **A separate `run dry-run` command**: splits shared options and history.
- **Only an environment variable**: easy to miss and unsafe in shared shells.
- **A boolean flag only**: less extensible for future modes.

## 11. Schedule and batch propagation

**Decision**: Add `mode` to `Schedule` and `ScheduledBatch`, defaulting to `real`. `schedule create`
accepts `--mode`; scheduler-created and manual batches inherit the schedule mode; the batch executor
passes it to `RunService.create_run`. Existing recurrence advance behavior is unchanged.

**Rationale**: FR-015 requires dry-run for scheduled and multi-repository work without a second
scheduler. Inheritance keeps the operator's choice explicit and auditable.

**Alternatives considered**:
- **Per-repository mode overrides**: useful later, but expands the configuration surface now.
- **A global scheduler mode**: cannot mix evaluation and delivery across schedules.
- **Separate dry-run schedules**: duplicates recurrence, lease, and batch logic.

## 12. Batch outcome mapping and counters

**Decision**: In dry-run batches, `COMPLETED` + `analysis_completed` maps to succeeded,
`no_candidate` and `guardrail_blocked` map to skipped with reason codes, validation failures and
execution errors map to failed, and pre-run exclusions remain skipped. Add
`analyzed_count`, `no_candidate_count`, and `guardrail_blocked_count` to `scheduled_batches` and
include them in the batch summary.

**Rationale**: FR-016 and US3 require distinct totals. Existing counters cannot distinguish
“analyzed successfully” from “no candidate”.

**Alternatives considered**:
- **Count every non-failed dry-run as succeeded**: loses the no-candidate and guardrail distinction.
- **Add many new batch item statuses**: larger migration and status-switch churn.
- **Derive counts from runs at read time**: extra joins and inconsistent retention.

## 13. Concurrency and existing runs

**Decision**: Dry-runs use the existing per-repository active-run lock. A scheduled or batch
dry-run skips a repository with an active run. An open Draft PR remains a skip reason in batch
execution to preserve current operational behavior.

**Rationale**: FR-014 requires the existing lock, and skipping avoids duplicate sandbox work.

**Alternatives considered**:
- **Allow concurrent dry-runs on one repository**: doubles resource use and races on reports.
- **Ignore open PRs for dry-run**: changes current batch behavior without a spec requirement.

## 14. Read-only credentials

**Decision**: Dry-run requires repository read access only. The GitHub adapter continues to use the
configured token for cloning and reads, but the dry-run path never calls fork, push, or PR
operations. Tests exercise a host that reports `can_push = false` and rejects any write method.

**Rationale**: FR-005 and SC-007 require read-only success without weakening real-run checks.

**Alternatives considered**:
- **Require a separate read-only token**: useful operationally but not required by the spec.
- **Skip access verification when read-only**: hides permission errors.

## 15. Interruption and recovery

**Decision**: Record `dry_run.interrupted` with the current stage and set
`analysis_outcome = interrupted` when a dry-run is cancelled, times out, or is recovered as stale.
The existing recovery service is extended to clean dry-run workspaces and never create remote
records.

**Rationale**: FR-025 requires an interruption record and no side effects.

**Alternatives considered**:
- **Treat interruption as a generic failure**: loses the dry-run-specific outcome.
- **Leave the workspace for manual inspection**: violates cleanup guarantees.

## 16. Redaction and report safety

**Decision**: Extract the existing `redact`/`sanitize_source` helper into a shared
`domain/redaction.py`, keep the lockfile module as a re-export, and apply redaction to the proposed
diff, validation logs, delivery preview, and report JSON before persistence. Secret scanning runs
on the same changed files as a real run.

**Rationale**: FR-011 and SC-011 require no tokens, credentials, or private source URLs in reports,
logs, or artifacts.

**Alternatives considered**:
- **Rely on the existing scanner only**: does not catch private URLs in diffs.
- **Store raw logs and redact on read**: a leak risk if an export bypasses the reader.
- **Keep the helper under lockfiles**: the dry-run report is not lockfile-specific.

## 17. Determinism and parity testing

**Decision**: For the same repository state, candidate inputs, and configuration, dry-run and real
mode use the same deterministic selection and change generation. Tests run one fixture through both
modes with the same fakes and compare candidate ID, diff text, guardrail result, and validation
outcome; only delivery differs.

**Rationale**: FR-020 and SC-005 require parity apart from external model variability.

**Alternatives considered**:
- **Compare only the selected candidate**: misses diff and validation drift.
- **Use live models in parity tests**: nondeterministic and slow.
- **Manually inspect two reports**: not repeatable.

## 18. Retention and artifacts

**Decision**: Retain `dry_run_reports` under the existing 90-day run retention and report artifacts
under the existing artifact retention. Purging a run cascades its dry-run report and artifacts.

**Rationale**: FR-022 requires the existing retention policy and avoids unbounded growth.

**Alternatives considered**:
- **Retain dry-run reports indefinitely**: unbounded growth.
- **Delete dry-run reports immediately**: loses the audit trail.

## Open Questions

None. All technical context items are resolved, and no `NEEDS CLARIFICATION` markers remain.
