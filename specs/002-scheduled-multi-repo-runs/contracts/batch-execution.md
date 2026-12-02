# Batch Execution Contract

**Feature**: `002-scheduled-multi-repo-runs`
**Owner**: `services/batch_executor.py` and the refactored `services/run_service.py`

## Batch Lifecycle

1. The scheduler creates a `queued` batch and one `queued` item per repository.
2. The executor claims the batch and transitions it to `running`.
3. The executor claims queued items, checks eligibility, and creates/runs one maintenance run per
   eligible item.
4. Each item reaches a terminal status; aggregate counts are updated atomically.
5. When all items are terminal, the batch reaches a terminal status.

## Eligibility Checks

An item is skipped with an actionable reason when:

- the repository is inactive or missing;
- the repository has an active run;
- the repository has an open Draft PR from a previous run;
- a run for the repository is awaiting human review;
- the repository is unsupported or credentials are missing.

Eligibility is checked immediately before run creation, inside the per-repository lock. A skip
never fails the batch.

## Run Integration

The existing `RunService` is split into two operations:

- `create_run(repository, requested_by, goal, batch_item_id)` — creates and persists a
  `MaintenanceRun` and enforces the per-repository active-run lock.
- `execute_run(run_id, repository, goal)` — executes the existing LangGraph workflow.

The batch executor calls both operations. The existing run workflow, state machine, guardrails,
sandbox, GitHub adapter, and Draft-PR-only behavior are unchanged.

## Concurrency

- The executor uses `ThreadPoolExecutor(max_workers=settings.max_concurrent_runs)`.
- The existing shared concurrency gate is used by both manual and batch execution in the same
  process.
- The per-repository active-run constraint remains the cross-process safety boundary.
- Version 1 assumes one scheduler/worker process for the global cap.
- Queue order is FIFO by batch item creation time.

## Item Status Mapping

| Run outcome | Item status | Reason |
|-------------|-------------|--------|
| Draft PR created, run `awaiting_human` | `awaiting_human` | none |
| Run `completed` without an outstanding PR | `succeeded` | none |
| Run `failed` | `failed` | run error code |
| Run `abandoned` with no candidate | `skipped` | `no_candidate` |
| Run `abandoned` by policy/guardrail | `skipped` | policy reason |
| Run `cancelled` | `cancelled` | operator cancellation |
| Not started due to ineligibility | `skipped` | eligibility reason |
| Not started due to batch time budget | `deferred` | `concurrency_limit` or time budget |

## Batch Completion Rules

- `completed`: all items are `awaiting_human` or `succeeded`.
- `partial`: at least one item succeeded/awaiting and at least one failed/skipped/deferred.
- `failed`: all items are `failed`.
- `cancelled`: the operator cancelled the batch.
- `skipped`: the occurrence was skipped before item creation (missed grace, overlap, empty scope).
- A batch with no items is `skipped` with a reason.

## Cancellation

- Cancelling a batch stops new items from starting.
- Queued items become `cancelled`.
- Running items are asked to stop on a best-effort basis; an already-created Draft PR is left for
  human review.
- Cancellation records the actor, time, and reason in automation audit events.
- Cancelling one item does not cancel other items.

## Idempotency

- A terminal batch is not executed again.
- A terminal item is not executed again.
- Item creation is unique per `(batch_id, repository_id)`.
- Run creation is protected by the existing one-active-run-per-repository constraint.
- Retrying the executor after a crash resumes queued items and preserves terminal items.

## Failure Isolation

- A failed item never aborts the batch.
- A failed run never prevents other items from starting.
- External rate limits are handled by the existing run-level retry policy; batch items do not add
  their own retry loop in version 1.
- The next scheduled occurrence is the natural retry point; operators can use `schedule run-now`
  for an immediate manual retry.

## Observability

- Batch and item transitions emit automation audit events.
- `batch show` renders per-item status, reason, run ID, and Draft PR link.
- The executor logs structured item start/finish events with run and batch identifiers.
