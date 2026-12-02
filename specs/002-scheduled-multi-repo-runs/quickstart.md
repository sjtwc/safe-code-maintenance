# Quickstart: Scheduled Multi-Repository Runs

**Feature**: `002-scheduled-multi-repo-runs`
**Purpose**: Validate scheduling, batch orchestration, isolation, and safety end-to-end. This is a
run guide, not implementation code.

## Prerequisites

- The existing agent is installed and configured (`uv sync`, sandbox image built, `.env` set).
- At least two registered repositories are available, for example `acme/widgets` and
  `acme/gadgets`.
- The scheduler database is migrated with `uv run scm-agent db upgrade`.
- The GitHub bot has read access to each repository and write access only to its fork.
- Docker is running for the underlying maintenance runs.

For deterministic validation, use local fixture repositories and the fake GitHub/model/sandbox
adapters from the test suite. Live GitHub validation is optional and follows the same commands.

## 1. Create a Repository Group

```bash
uv run scm-agent group create nightly-maintenance \
  --repo acme/widgets \
  --repo acme/gadgets \
  --description "Nightly dependency maintenance"
```

Expected: a paused group with two members and an automation audit event.

## 2. Create a Schedule (Starts Paused)

```bash
uv run scm-agent schedule create nightly-deps \
  --group nightly-maintenance \
  --daily 09:00 \
  --timezone America/New_York \
  --goal deps
```

Expected: the schedule is created in `paused` state and has no next occurrence.

Verify:

```bash
uv run scm-agent schedule list
uv run scm-agent schedule show nightly-deps
```

## 3. Enable the Schedule

```bash
uv run scm-agent schedule enable nightly-deps
uv run scm-agent schedule show nightly-deps
```

Expected: state `enabled`, a UTC `next_run_at`, and a human-readable next occurrence in
`America/New_York`.

## 4. Run a Deterministic Tick

Use a timestamp equal to the due occurrence:

```bash
uv run scm-agent scheduler tick --now 2026-12-03T14:00:00Z
```

Expected:

- one scheduled batch is created;
- the batch is `queued`;
- one item is created per eligible repository;
- duplicate repositories are de-duplicated;
- the schedule's next occurrence advances to the next local 09:00.

A second tick with the same `--now` MUST create no duplicate batch.

## 5. Execute the Batch

```bash
uv run scm-agent batch list
uv run scm-agent batch run <batch-id>
uv run scm-agent batch show <batch-id>
```

Expected:

- the batch moves through `running` to `completed` or `partial`;
- each eligible repository has an independent run and Draft PR link;
- every item has a status and, when applicable, an actionable reason;
- no repository is silently dropped.

If an item is skipped because a repository already has an active run, open Draft PR, or run
awaiting human review, the other items still complete.

## 6. Verify the Safety Guarantees

For each repository that produced a Draft PR:

1. The PR is a Draft.
2. The PR head is the bot fork branch, not the upstream repository.
3. The upstream default branch is unchanged.
4. No merge, auto-merge, or ready-for-review action occurred.
5. The batch item points to the run ID and Draft PR.

Confirm the batch summary:

```bash
uv run scm-agent batch show <batch-id> --json
```

## 7. Pause, Resume, Delete, and Run Now

```bash
uv run scm-agent schedule pause nightly-deps
uv run scm-agent schedule show nightly-deps

uv run scm-agent schedule resume nightly-deps
uv run scm-agent schedule run-now nightly-deps
```

Expected:

- pausing prevents future batches;
- resuming restores the next occurrence;
- `run-now` creates a manual batch without changing `next_run_at`;
- the manual batch uses the same safeguards and is recorded as `manual`.

Cancel a queued item or a batch:

```bash
uv run scm-agent batch cancel <batch-id> --item acme/gadgets
uv run scm-agent batch cancel <batch-id>
```

Expected: cancellation records the actor, time, and reason; a running item stops on a best-effort
basis; a Draft PR already created is left for human review.

## 8. Overlap and Missed Occurrence Behavior

### Overlap

While a batch for `nightly-deps` is still `running`, tick again at the next occurrence. Expected: a
skipped batch with reason `previous_occurrence_running`; no concurrent batch for the same schedule.

### Missed Occurrence

Tick more than one hour after a due occurrence. Expected: a skipped batch with reason
`missed_grace_window`, and the next occurrence advances.

### Catch-Up

Simulate multiple missed occurrences. Expected: at most 24 are processed per tick, each is run or
skipped deterministically, and no duplicate batch is created for the same occurrence.

## 9. Daylight-Saving Behavior

Create a schedule at `02:30 America/New_York` and inspect the occurrence around the spring-forward
gap. Expected: the occurrence is adjusted to the first valid local time after the gap and the
adjustment is recorded in the audit trail. Around the fall-back overlap, the first occurrence
(`fold=0`) is used.

Verify:

```bash
uv run scm-agent schedule show <schedule-id> --json
```

## 10. Run the Scheduler Loop

For real scheduled operation:

```bash
uv run scm-agent scheduler run --poll-seconds 30
```

Expected:

- the loop acquires the scheduler lease;
- it ticks on the interval and executes queued batches;
- it refreshes the lease;
- a second `scheduler run` exits `7` because the lease is held;
- `Ctrl-C` stops new ticks and releases the lease.

## 11. Run the Test Suite

```bash
uv run pytest
uv run pytest -m docker
```

The scheduling tests cover recurrence, DST, idempotency, eligibility, failure isolation,
concurrency, cancellation, CLI contracts, and a deterministic end-to-end batch.

## Troubleshooting

| Symptom | Check |
|---------|-------|
| No batch appears | schedule enabled, `next_run_at` due, scheduler lease held, `--now` correct |
| Duplicate batch | unique occurrence constraint and scheduler lease |
| All items skipped | repositories already active, open PRs, or awaiting human review |
| Batch never completes | a batch item is still `running`; inspect `batch show` and `run status` |
| `scheduler run` exits `7` | another scheduler holds the lease |
| DST occurrence looks off | inspect the audit details and the recurrence examples |
| Batch partial | some items failed/skipped; inspect per-item reasons and links |

## References

- [spec.md](./spec.md) — user scenarios, requirements, success criteria
- [plan.md](./plan.md) — architecture and constitution check
- [research.md](./research.md) — scheduling, concurrency, and timezone decisions
- [data-model.md](./data-model.md) — schema and state transitions
- [contracts/cli-scheduling.md](./contracts/cli-scheduling.md) — command surface
- [contracts/scheduler.md](./contracts/scheduler.md) — tick and lease contract
- [contracts/batch-execution.md](./contracts/batch-execution.md) — item lifecycle
- [contracts/schedule-recurrence.md](./contracts/schedule-recurrence.md) — recurrence and DST rules
