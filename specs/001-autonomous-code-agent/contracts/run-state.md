# Run State Contract

**Feature**: `001-autonomous-code-agent`
**Owner**: `domain/state_machine.py` and the run service

## State Diagram

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> analyzing: run.started
    analyzing --> change_prepared: candidate.selected
    analyzing --> abandoned: no_candidate
    analyzing --> failed: analysis.failed
    change_prepared --> validating: validation.started
    validating --> draft_pr_created: validation.passed
    validating --> change_prepared: validation.retry
    validating --> failed: validation.failed
    draft_pr_created --> awaiting_human: pr.created
    draft_pr_created --> failed: pr.failed
    awaiting_human --> completed: human.merged
    awaiting_human --> completed: human.closed
    queued --> abandoned: run.cancelled
    analyzing --> abandoned: run.cancelled
    change_prepared --> abandoned: run.cancelled
    validating --> abandoned: run.cancelled
    draft_pr_created --> abandoned: run.cancelled
    awaiting_human --> abandoned: run.cancelled
    queued --> failed: system.error
    analyzing --> failed: system.error
    change_prepared --> failed: system.error
    validating --> failed: system.error
    draft_pr_created --> failed: system.error
    completed --> [*]
    failed --> [*]
    abandoned --> [*]
```

## Transition Rules

| From | Event | To | Guard |
|------|-------|----|-------|
| `queued` | `run.started` | `analyzing` | repository access verified |
| `analyzing` | `candidate.selected` | `change_prepared` | exactly one candidate selected |
| `analyzing` | `no_candidate` | `abandoned` | no eligible candidate |
| `analyzing` | `analysis.failed` | `failed` | unrecoverable typed error |
| `change_prepared` | `validation.started` | `validating` | workspace and change set ready |
| `validating` | `validation.passed` | `draft_pr_created` | post-change checks and guardrails pass |
| `validating` | `validation.retry` | `change_prepared` | `attempt < max_repair_attempts` |
| `validating` | `validation.failed` | `failed` | attempts exhausted or non-retryable |
| `draft_pr_created` | `pr.created` | `awaiting_human` | Draft PR exists |
| `draft_pr_created` | `pr.failed` | `failed` | PR creation failed after retries |
| `awaiting_human` | `human.merged` | `completed` | PR merged; outcome `merged` |
| `awaiting_human` | `human.closed` | `completed` | PR closed unmerged; outcome `closed_unmerged` |
| any non-terminal | `run.cancelled` | `abandoned` | human cancellation or policy rejection |
| any non-terminal | `system.error` | `failed` | unrecoverable error |

`completed`, `failed`, and `abandoned` are terminal. No transition leaves a terminal state.

## Audit Event Names

Every transition emits an `audit_events` row with a stable action name:

```text
run.created
run.started
access.verified
access.denied
analysis.started
analysis.completed
candidate.selected
no_candidate
workspace.prepared
baseline.started
baseline.passed
baseline.failed
change.applied
guardrail.passed
guardrail.blocked
validation.started
validation.passed
validation.failed
validation.retried
pr.created
pr.failed
human.merged
human.closed
human.changes_requested
run.cancelled
run.completed
run.failed
run.abandoned
recovery.stale_run_failed
```

## Approval Semantics

- Reaching `awaiting_human` is the agent's terminal action. The agent does not merge, approve,
  request changes, close, mark ready for review, or enable auto-merge.
- `human.merged` and `human.closed` are recorded by `scm-agent sync` from the upstream PR state.
- A request for changes does not resume the agent. A new explicit run is required, consistent with
  FR-022.

## Recovery

- A heartbeat is persisted during active stages.
- On `scm-agent recover` or CLI startup, runs with a stale heartbeat are marked `failed` with
  `error_code = stale_run`.
- Recovery removes orphan sandbox containers and unpublished local branches. A pushed branch or
  open Draft PR is left intact for human review.
- Recovery emits `recovery.stale_run_failed` and never deletes audit events.

## Cancellation

- `scm-agent run cancel` transitions a non-terminal run to `abandoned`.
- If a Draft PR already exists, it is left in place; the human decides whether to close it.
- Cancellation cleans up sandbox containers and unpublished branches.

## CLI Status Mapping

`run status` reports the stored state name and a human label:

| State | Label |
|-------|-------|
| `queued` | Queued |
| `analyzing` | Analyzing repository |
| `change_prepared` | Change prepared |
| `validating` | Running checks |
| `draft_pr_created` | Draft PR created |
| `awaiting_human` | Awaiting human review |
| `completed` | Completed |
| `failed` | Failed |
| `abandoned` | Abandoned |
