# Dry-Run Scheduled and Batch Contract

**Feature**: `004-dry-run-analysis`

## Schedule Mode

```bash
scm-agent schedule create nightly-deps \
  --group nightly \
  --daily 09:00 \
  --timezone UTC \
  --goal deps \
  --mode dry_run
```

- `mode` defaults to `real`.
- `--dry-run` is accepted as an alias.
- The mode is stored on the schedule and copied to each batch at creation.
- Changing a schedule's mode does not rewrite historical batches.
- A scheduled dry-run still advances `next_run_at` normally and creates no real run.

## Batch Mode

- Manual and scheduled batches inherit `mode` from their schedule.
- `batch show` and `batch list` include the mode.
- The batch executor passes the mode to `RunService.create_run`.
- Every repository gets its own run and report.
- One repository failure does not stop the batch.

## Per-Repository Outcome Mapping

| Run result | Batch item status | Counter |
|------------|-------------------|---------|
| `completed` + `analysis_completed` | `succeeded` | `analyzed_count` and `succeeded_count` |
| `completed` + `no_candidate` | `skipped` (`no_candidate`) | `no_candidate_count` and `skipped_count` |
| `completed` + `guardrail_blocked` | `skipped` (`guardrail_blocked`) | `guardrail_blocked_count` and `skipped_count` |
| `failed` + `validation_failed` | `failed` | `failed_count` |
| `failed` + `execution_error` | `failed` | `failed_count` |
| `abandoned` + `interrupted` | `skipped` (`interrupted`) | `skipped_count` |
| pre-run exclusion | `skipped` | `skipped_count` |
| deferred by time budget | `deferred` | `deferred_count` |

`analyzed_count + no_candidate_count + guardrail_blocked_count + failed_count + skipped_count` MUST
NOT exceed `total_items`; deferred and cancelled items are counted separately.

## Batch Summary

`batch show` and the batch JSON MUST include:

- mode;
- total items;
- analyzed, no-candidate, guardrail-blocked, failed, skipped, deferred, and cancelled counts;
- per-item run ID and report reference;
- an explicit `draft_prs_created: 0` statement for dry-run batches.

## Failure Isolation

- A missing or inactive repository is skipped with `inactive_repository`.
- An active run is skipped with `active_run`.
- An open Draft PR is skipped with `open_pull_request`.
- An unsupported repository is skipped or failed with an actionable reason.
- A failed dry-run does not prevent other repositories from running.
- The batch itself completes even when every item is skipped or failed.

## Recurrence Behavior

- A scheduled dry-run occurrence advances the schedule exactly like a real occurrence.
- Overlapping occurrences are still skipped.
- Missed occurrences still produce skipped batches with reasons.
- No real run or Draft PR is created by a dry-run occurrence.

## Concurrency

- The existing per-repository active-run lock applies.
- The existing batch concurrency limit applies to dry-runs.
- The existing batch time budget applies; remaining items are deferred with a reason.
