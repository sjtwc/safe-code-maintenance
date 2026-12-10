# Scheduling Operations Guide

## Overview

Schedules create batches of independent maintenance runs. Each batch contains one item per
eligible repository. Every item uses the normal single-repository workflow and stops at a Draft PR.

## Groups

```bash
scm-agent group create nightly --repo owner/a --repo owner/b
scm-agent group list
scm-agent group show nightly
scm-agent group update nightly --add-repo owner/c
scm-agent group delete nightly
```

A group cannot be deleted while any schedule references it, including a soft-deleted schedule.
Repository membership changes apply to future batches only.

## Schedules

```bash
scm-agent schedule create nightly-deps \
  --group nightly \
  --daily 09:00 \
  --timezone America/New_York \
  --goal deps
scm-agent schedule list
scm-agent schedule show nightly-deps
scm-agent schedule enable nightly-deps
scm-agent schedule pause nightly-deps
scm-agent schedule run-now nightly-deps
scm-agent schedule delete nightly-deps
```

New schedules start paused. Enable computes the next occurrence after the current time. Pausing
clears the next occurrence but does not stop an in-flight batch.

## Scheduler

```bash
# Continuous operation
scm-agent scheduler run --poll-seconds 30

# One deterministic tick, useful for tests and external cron
scm-agent scheduler tick --now 2026-12-03T14:00:00Z
```

The scheduler acquires a lease so only one process creates scheduled batches. A second
`scheduler run` exits with code `7` while the lease is held. `scheduler tick` returns a summary and
does not fail just because another process holds the lease.

## Batch execution

```bash
scm-agent batch list
scm-agent batch show <batch-id>
scm-agent batch run <batch-id>
scm-agent batch cancel <batch-id>
scm-agent batch cancel <batch-id> --item owner/name
```

`scheduler run` executes queued batches automatically. `batch run` is useful for deterministic
validation and external schedulers.

## Safety and failure behavior

- One active run per repository.
- Repositories with an active run, open Draft PR, or awaiting-human run are skipped.
- One repository failure does not stop the rest of the batch.
- Empty groups and missed occurrences create skipped batches with reasons.
- Overlapping occurrences of the same schedule are skipped.
- The Draft-PR-only and human-merge guarantees are unchanged.
- A scheduled item is never merged by the agent.
- Lockfile-aware dependency upgrades use the same detection, guardrails, validation, and evidence
  path as manual runs. See `docs/lockfile-upgrades.md` for supported setups and failure codes.
- Dry-run schedules (`--mode dry_run`) produce per-repository analysis reports and never open Draft
  PRs. Batch summaries expose analyzed, no-candidate, and guardrail-blocked counts. See
  `docs/dry-run.md` for details.
- Run `scm-agent repo doctor --group <name>` before enabling schedules to verify readiness. See
  `docs/diagnostics.md`.

## Time zones and DST

Daily and weekly schedules use the configured IANA timezone. During a spring-forward gap, the
occurrence moves to the first valid local time. During a fall-back overlap, the first occurrence is
used. Custom intervals are elapsed-time intervals and are not adjusted for DST.

## Recovery

If the scheduler stops or the host restarts, queued batches remain visible. Restart
`scheduler run` or invoke `scheduler tick` followed by `batch run`. The scheduler lease expires and
can be taken over by the next process. Missed occurrences are run once within the one-hour grace
window or recorded as skipped.

## Retention

Scheduled batches, items, and automation audit events use the existing 90-day retention default.
Schedules and groups remain until deleted. Soft-deleted schedules preserve batch history.
