# Schedule Recurrence Contract

**Feature**: `002-scheduled-multi-repo-runs`
**Owner**: `domain/recurrence.py`

## Supported Recurrences

| Type | Fields | Semantics |
|------|--------|-----------|
| Daily | `time_of_day`, `timezone` | Every local day at the configured local time. |
| Weekly | `time_of_day`, `weekday` (0 = Monday), `timezone` | Every configured local weekday at the local time. |
| Custom | `interval_minutes >= 60` | Every N elapsed minutes from the previous occurrence. |

`time_of_day` is `HH:MM` in 24-hour local time.

## Timezone Rules

- Timezones are IANA names, for example `UTC`, `America/New_York`, `Europe/London`.
- The default timezone is `UTC`.
- Daily and weekly occurrences are computed in local wall-clock time.
- Custom intervals are elapsed-time intervals and are not adjusted for DST.

## Daylight-Saving Rules

- **Nonexistent local time** (spring forward): advance to the first valid local time after the
  gap. Record a `dst_adjusted` audit detail.
- **Ambiguous local time** (fall back): use the first occurrence (`fold=0`). Record a
  `dst_adjusted` audit detail.
- The next occurrence is always strictly after the reference time. If the reference time equals
  an occurrence, the following occurrence is returned.

## Next-Occurrence Examples

| Timezone | Schedule | Reference | Next |
|----------|----------|-----------|------|
| UTC | daily 09:00 | 2026-12-03T09:00Z | 2026-12-04T09:00Z |
| America/New_York | daily 09:00 | 2026-03-07T14:00Z | 2026-03-08T13:00Z (EDT) |
| America/New_York | daily 02:30 | 2026-03-08T00:00Z | 2026-03-08T07:00Z (first valid time after the gap) |
| America/New_York | weekly 0 09:00 | 2026-11-02T14:00Z | 2026-11-09T14:00Z |
| UTC | custom 90 minutes | 2026-12-03T09:00Z | 2026-12-03T10:30Z |

## Schedule State Semantics

- A new schedule is `paused` and has no `next_run_at`.
- Enabling computes `next_run_at` strictly after the current time.
- Pausing clears `next_run_at`.
- Deleting soft-deletes the schedule and clears `next_run_at`; batch history remains.
- Editing the recurrence or timezone of an enabled schedule recomputes `next_run_at` and records
  an audit event.
- Manual `run-now` does not change `next_run_at`.

## Missed Occurrences

- A missed occurrence is one whose `next_run_at` is in the past.
- If the occurrence is within the one-hour grace window, it runs once.
- If it is older than the grace window, it is recorded as skipped with reason
  `missed_grace_window`.
- Catch-up is capped at 24 occurrences per tick; remaining occurrences are processed on later
  ticks.
- Missed occurrences never create duplicate batches for the same `(schedule_id, occurrence_at)`.

## Overlap

- If the previous occurrence of the same schedule is still `queued` or `running`, the new
  occurrence is skipped with reason `previous_occurrence_running`.
- Different schedules targeting the same repository rely on the per-repository lock; the later
  item is skipped with reason `active_run`.

## Scope Snapshot

- A batch's repository items are created from the schedule's repository or group membership at
  occurrence time.
- Editing a group affects future batches only.
- Duplicate repositories are de-duplicated before items are created.
- An empty scope creates a `skipped` batch with reason `empty_group`.

## Validation

- Daily and weekly schedules require a valid `HH:MM`; weekly requires weekday 0–6.
- Custom intervals must be at least 60 minutes.
- Exactly one scope target is required.
- The timezone must be a valid IANA timezone.
- The schedule name must be unique.
