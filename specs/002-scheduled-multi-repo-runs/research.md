# Phase 0 Research: Scheduled Multi-Repository Runs

**Feature**: `002-scheduled-multi-repo-runs`
**Date**: 2026-12-03

No unresolved `NEEDS CLARIFICATION` items remain. The decisions below resolve the technical
context and record the alternatives considered.

## 1. Scheduler runtime: in-process loop plus one-shot tick

**Decision**: Implement a `SchedulerService.tick(now)` operation and a thin
`scm-agent scheduler run` loop that calls it every 30 seconds. Also expose
`scm-agent scheduler tick` for deterministic tests and external cron-style invocation.

**Rationale**: A single tick operation is easy to test with a fake clock, retries cleanly after a
crash, and avoids coupling scheduling to a long-running process. The loop makes the product usable
without external tooling, while the tick command supports operators who already run cron or a
process supervisor.

**Alternatives considered**:
- **APScheduler**: adds a third-party dependency and hides due-time/idempotency semantics.
- **External cron only**: no built-in schedule management or recovery; operators must maintain
  another system.
- **Long-running daemon only**: harder to test and operate; a one-shot tick is a better primitive.

## 2. Recurrence and time zones: custom `zoneinfo` calculator

**Decision**: Store daily, weekly, or custom-interval recurrence with a timezone. Compute the next
occurrence with the Python standard library `zoneinfo`, using local wall-clock time for daily and
weekly schedules and elapsed time for custom intervals.

**Rationale**: Daily and weekly schedules should remain at the same local time across daylight
saving. `zoneinfo` is available in the standard library and avoids a new dependency. Custom
intervals are elapsed-time based and do not need local-time arithmetic.

**Alternatives considered**:
- **`croniter`**: cron syntax is powerful but adds a dependency and is harder for operators than
  daily/weekly/custom presets.
- **Fixed UTC intervals**: simple, but daily schedules drift by an hour across DST.
- **Store only the next occurrence and recompute manually**: error-prone and hard to audit.

## 3. Daylight-saving edge handling

**Decision**: For a nonexistent local time during a spring-forward gap, advance to the first valid
local time after the gap. For an ambiguous local time during a fall-back overlap, use the first
occurrence (`fold=0`). Record the chosen occurrence in the schedule's audit trail when the
calculation is adjusted.

**Rationale**: The behavior is deterministic and preserves the intended maintenance window as
closely as possible. Operators can see when an adjustment occurred.

**Alternatives considered**:
- **Skip the occurrence**: loses a maintenance window.
- **Run at both ambiguous times**: creates duplicate runs.
- **Use UTC only**: avoids DST but changes the local maintenance time.

## 4. Batch execution: refactor `RunService` and use a bounded thread pool

**Decision**: Split `RunService.start` into `create_run` and `execute_run`. Add a
`BatchExecutor` that creates one run per batch item and executes items through a
`ThreadPoolExecutor(max_workers=settings.max_concurrent_runs)` using the shared `RunService`
concurrency gate.

**Rationale**: The existing maintenance workflow stays in one place. The batch executor controls
fan-out, preserves per-repository locks, and can isolate failures. Threads are sufficient for I/O-
and subprocess-bound work and need no new dependency.

**Alternatives considered**:
- **Spawn a subprocess per repository**: strong isolation but heavy and duplicates configuration
  and credential handling.
- **Run items sequentially**: safe but too slow for 50 repositories.
- **Unbounded thread pool**: risks resource exhaustion and GitHub rate limits.

## 5. Idempotency and ordering

**Decision**: Enforce idempotency in SQLite with a partial unique index on
`(schedule_id, occurrence_at)` for scheduled batches and a unique constraint on
`(batch_id, repository_id)` for items. Use `BEGIN IMMEDIATE` for scheduler transactions and create
the batch plus its items atomically.

**Rationale**: Database constraints survive restarts and duplicate ticks. They prevent duplicate
batches even if a scheduler tick is retried or two processes race.

**Alternatives considered**:
- **In-memory locks**: lost on restart; do not protect multiple processes.
- **File locks**: less visible and harder to audit.
- **Check-then-insert without a constraint**: race-prone.

## 6. Scheduler lease

**Decision**: Use a single-row `scheduler_leases` table with holder, heartbeat, and expiry. A
scheduler instance must acquire or renew the lease before creating batches. A stale lease expires
and can be taken over.

**Rationale**: Version 1 is single-host but may still have overlapping ticks or stale processes.
The lease makes duplicate batch creation unlikely even before unique constraints are considered,
and gives operators a clear "scheduler is running" signal.

**Alternatives considered**:
- **No lease**: duplicate ticks are possible.
- **Multi-instance distributed scheduler**: out of scope for version 1.
- **OS-level singleton**: platform-specific and harder to test.

## 7. Overlap policy

**Decision**: If a schedule's previous occurrence is still running, skip the new occurrence and
record it with reason `previous_occurrence_running`. Different schedules that target the same
repository rely on the per-repository lock; the second schedule skips the repository with a reason.
Global concurrency queues remaining items within the same batch.

**Rationale**: Skipping avoids an unbounded backlog of stale scheduled work. Queueing makes sense
for items within a batch, which are already represented and bounded.

**Alternatives considered**:
- **Queue every overlapping occurrence**: can accumulate a large backlog after downtime or long
  runs.
- **Run overlapping occurrences concurrently**: increases rate-limit pressure and duplicate PR
  risk.

## 8. Missed occurrences and catch-up

**Decision**: When the scheduler resumes after downtime, process missed occurrences in order. Run
an occurrence once if it is within a one-hour grace window; otherwise record it as skipped with a
reason. Cap catch-up at 24 occurrences per tick to avoid a thundering herd.

**Rationale**: The policy preserves recent maintenance while avoiding a flood of stale runs. The
cap keeps a tick bounded.

**Alternatives considered**:
- **Run all missed occurrences**: unbounded and operationally dangerous.
- **Skip all missed occurrences**: loses recent maintenance.
- **Run only the latest**: simple but hides missed history.

## 9. Repository eligibility

**Decision**: Skip a repository with an actionable reason when it is inactive, has an active run,
has an open Draft PR, or has a run awaiting human review. Continue with the rest of the batch.

**Rationale**: The existing one-active-run-per-repository rule and human review gate remain
authoritative. Skipping avoids duplicate branches and PRs.

**Alternatives considered**:
- **Queue the repository for later**: can create stale work and complicate batch completion.
- **Fail the whole batch**: violates failure isolation.

## 10. Batch and item state model

**Decision**: Batch statuses are `queued`, `running`, `completed`, `partial`, `failed`, `cancelled`,
and `skipped`. Item statuses are `queued`, `running`, `awaiting_human`, `succeeded`, `failed`,
`skipped`, `cancelled`, and `deferred`.

**Rationale**: The statuses distinguish a Draft PR awaiting review from a failed run and from a
policy skip. `partial` captures a batch where some repositories succeeded and others did not.
`skipped` at the batch level records missed or overlapping occurrences.

**Alternatives considered**:
- **Reuse run statuses only**: cannot represent batch-level skips or partial success.
- **Boolean success/failure**: loses actionable detail.

## 11. Audit trail

**Decision**: Add an `automation_audit_events` table for group, schedule, batch, and item actions.
Keep the existing run-level `audit_events` table unchanged.

**Rationale**: Schedule and batch events are not tied to a single run. A separate table avoids
making `run_id` nullable in the existing audit schema and keeps run reports simple.

**Alternatives considered**:
- **Extend `audit_events` with nullable run/schedule/batch IDs**: more invasive migration and
  more complex queries.
- **Logs only**: not queryable enough for operator review.

## 12. Schedule management interface

**Decision**: Add CLI commands for groups, schedules, batches, and the scheduler. New schedules
start paused and must be explicitly enabled.

**Rationale**: The project is CLI-first, and commands are scriptable and auditable. Starting paused
prevents an accidental schedule from creating unattended PRs immediately.

**Alternatives considered**:
- **Configuration file only**: less discoverable and harder to change safely.
- **Web UI**: out of scope for version 1.

## 13. Retention and purge

**Decision**: Retain batches, items, and automation audit events for the existing 90-day default.
Keep schedules and groups until the operator deletes them; soft-delete schedules so batch history
remains queryable. Extend the existing purge operation to automation records.

**Rationale**: Operators need recent batch history but the database must remain bounded. Schedule
definitions are lightweight and should survive history purge.

**Alternatives considered**:
- **Indefinite retention**: unbounded growth.
- **Cascade-delete schedules with batches**: loses audit history.

## 14. Failure isolation and retries

**Decision**: A failed or skipped item never stops the batch. Version 1 does not automatically retry
failed items within the same batch; the next scheduled occurrence tries again. Transient external
failures continue to use the existing run-level retry policy.

**Rationale**: Automatic batch retries can amplify rate limits and duplicate work. The next
occurrence is a natural retry point, and operators can trigger the schedule manually if needed.

**Alternatives considered**:
- **Retry every failed item immediately**: rate-limit amplification and duplicate risk.
- **Manual-only retries**: slower but simpler; `schedule run-now` covers it.

## 15. Concurrency across manual and scheduled runs

**Decision**: Both manual and scheduled runs share the per-repository lock. The shared
`RunService` concurrency gate is process-local; version 1 assumes a single scheduler/worker process
for the global cap. The scheduler lease prevents duplicate scheduler instances.

**Rationale**: The existing architecture is single-host. Per-repository database locks remain the
safety boundary even if a manual CLI run happens in another process.

**Alternatives considered**:
- **Database-backed global concurrency counter**: more precise across processes but adds locking
  and contention complexity.
- **No global cap**: risks resource exhaustion.

## 16. Testing strategy

**Decision**: Use a fake clock for recurrence and tick tests, in-memory SQLite for idempotency and
state tests, fake `RunService` executions for batch concurrency and failure isolation, contract
tests for the new CLI, and a deterministic end-to-end scheduled batch test with local repositories
and fake GitHub/model/sandbox adapters. DST tests use `America/New_York` and `Europe/London`.

**Rationale**: Scheduling bugs are mostly deterministic time and state bugs. Fakes make them
repeatable and fast. The end-to-end test proves the batch-to-Draft-PR path without live credentials.

**Alternatives considered**:
- **Live scheduled runs in tests**: flaky and credential-dependent.
- **Unit tests only**: would not prove batch orchestration or CLI behavior.

## Open Questions

None. All technical context items are resolved, and no `NEEDS CLARIFICATION` markers remain.
