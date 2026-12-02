# Scheduler Contract

**Feature**: `002-scheduled-multi-repo-runs`
**Owner**: `services/scheduler_service.py` and `workers/scheduler_loop.py`

## Tick Operation

`SchedulerService.tick(now)` is the only operation that creates scheduled batches.

### Preconditions

- The caller holds the scheduler lease, or the tick acquires it atomically.
- The scheduler database connection applies the existing SQLite PRAGMAs.
- `now` is an ISO 8601 UTC timestamp.

### Algorithm

1. Acquire or renew the `scheduler` lease. If another live holder exists, return
   `{"batches_created": 0, "batches_skipped": 0, "items_created": 0, "lease_held": true}`.
2. Select enabled schedules with `next_run_at <= now`, ordered by `next_run_at`, up to the
   catch-up cap of 24.
3. For each schedule, within a `BEGIN IMMEDIATE` transaction:
   - Re-read the schedule and confirm it is still enabled.
   - Use `next_run_at` as the occurrence timestamp.
   - If a scheduled batch already exists for `(schedule_id, occurrence_at)`, skip it.
   - If the previous occurrence of the same schedule is still `queued` or `running`, create a
     `skipped` batch with reason `previous_occurrence_running`.
   - If `now - occurrence_at` exceeds the one-hour grace window, create a `skipped` batch with
     reason `missed_grace_window`.
   - Otherwise, create a `queued` batch and one `queued` item per unique eligible repository in
     scope. Empty scope creates a `skipped` batch with reason `empty_group`.
   - Advance `next_run_at` to the next occurrence strictly after the current `next_run_at`, using
     the recurrence contract. Persist the new next run even when the occurrence is skipped.
4. Refresh the lease heartbeat.
5. Return the tick summary.

### Guarantees

- A schedule occurrence creates at most one scheduled batch.
- A batch contains at most one item per repository.
- A tick never deletes or rewrites completed batches.
- A tick never creates a run directly; batch execution owns run creation.
- A tick never changes the schedule's scope or recurrence.
- A tick advances `next_run_at` monotonically.

## Scheduler Lease

- Lease name is fixed: `scheduler`.
- A lease has a holder, `acquired_at`, `heartbeat_at`, and `expires_at`.
- A live lease is one whose `expires_at` is at or after `now`.
- An expired lease may be replaced inside a `BEGIN IMMEDIATE` transaction.
- The scheduler loop refreshes the lease every tick and on a shorter heartbeat interval.
- On graceful shutdown, the lease is released.
- A stale process cannot create batches after losing the lease.

## Scheduler Loop

`scm-agent scheduler run`:

- Acquires the lease.
- Runs `tick(now)` every `poll_seconds` (default 30).
- After each tick, invokes the batch executor for queued batches.
- Refreshes the lease heartbeat.
- Logs a structured summary per tick.
- Handles `SIGINT`/`SIGTERM` by stopping new ticks and releasing the lease.
- Does not stop an in-flight batch; batch cancellation is explicit.

`scm-agent scheduler tick`:

- Performs one tick and exits.
- Intended for deterministic tests, CI, and external cron.
- If another live scheduler holds the lease, exits `0` with `lease_held: true` rather than
  treating it as an error.

## Error Handling

| Condition | Behavior |
|-----------|----------|
| Lease held by another live process | No work; exit 0 for tick, exit 7 for `scheduler run` |
| Invalid schedule recurrence | Record a skipped batch with reason; continue other schedules |
| Invalid timezone | Schedule cannot be enabled; validation error |
| Database busy | Retry with backoff up to the busy timeout; then fail the tick |
| One schedule fails | Continue other due schedules and report the failure |
| Duplicate occurrence | Unique constraint prevents the batch; tick reports it as skipped |
| Catch-up cap reached | Process the cap and leave remaining occurrences for the next tick |

## Observability

Each tick emits a structured summary:

```json
{
  "batches_created": 1,
  "batches_skipped": 0,
  "items_created": 4,
  "schedules_processed": 1,
  "lease_held": true,
  "duration_ms": 42
}
```

Schedule and batch mutations emit automation audit events.
