# CLI Scheduling Contract

**Feature**: `002-scheduled-multi-repo-runs`
**Surface**: `scm-agent` console command

## Global Conventions

The existing CLI conventions apply:

- Human-readable output by default; `--json` emits a JSON envelope.
- Progress and diagnostics go to stderr; results go to stdout.
- `--no-color`, `--verbose`, and `--debug` keep their existing behavior.
- Errors are actionable and never print secrets or stack traces by default.
- Exit codes remain `0` success, `1` internal, `2` usage/config, `3` not found, `4` policy,
  `5` external service, `6` validation, `7` conflict/concurrent, `8` timeout.

## Group Commands

### `scm-agent group create <name> --repo <owner/name> [--repo ...]`

Creates an explicit repository group.

Options:

- `--repo <owner/name>`: repeatable; at least one registered repository.
- `--description <text>`: optional.

Behavior:

- Rejects duplicate group names and unregistered repositories.
- Rejects duplicate repositories in the same group.
- Exits `4` when a repository is inactive or unsupported.
- Records an automation audit event.

### `scm-agent group list [--json]`

Lists groups with member count, active state, and schedule count.

### `scm-agent group show <name-or-id> [--json]`

Shows members, active state, schedules, and recent batch summaries.

### `scm-agent group update <name> [--add-repo <owner/name>] [--remove-repo <owner/name>] [--description <text>]`

Edits a group. Changes apply to future batches; in-flight batches keep their existing items.

### `scm-agent group delete <name>`

Deletes an empty group. Refuses while schedules reference it; exits `7`.

## Schedule Commands

### `scm-agent schedule create <name> --repo <owner/name> [recurrence] [options]`

### `scm-agent schedule create <name> --group <name> [recurrence] [options]`

Creates a schedule in the **paused** state.

Scope:

- Exactly one of `--repo <owner/name>` or `--group <name>` is required.

Recurrence (exactly one):

- `--daily HH:MM`
- `--weekly <0-6> HH:MM` (0 = Monday)
- `--every-minutes <N>` where `N >= 60`

Options:

- `--timezone <IANA>`: defaults to `UTC`.
- `--goal <auto|deps|bug>`: defaults to `auto`.

Behavior:

- Validates the recurrence, timezone, and scope.
- Does not create batches until explicitly enabled.
- Records an automation audit event.

### `scm-agent schedule list [--json]`

Lists schedules with scope, recurrence, timezone, state, next occurrence, and last batch outcome.

### `scm-agent schedule show <name-or-id> [--json]`

Shows the schedule definition, next occurrences, recent batches, and audit events.

### `scm-agent schedule enable <name-or-id>`

Enables a paused schedule and computes the next occurrence strictly after the current time.

### `scm-agent schedule pause <name-or-id>`

Pauses a schedule. No new batches are created; an in-flight batch continues unless cancelled.

### `scm-agent schedule delete <name-or-id> [--force]`

Soft-deletes a schedule. Future batches stop; completed batch history remains. Without `--force`,
refuses while a batch is running.

### `scm-agent schedule run-now <name-or-id>`

Creates a manual batch immediately using the current scope. The schedule's next occurrence is not
changed. The batch uses the same safeguards as a scheduled batch.

## Batch Commands

### `scm-agent batch list [--schedule <name-or-id>] [--status <status>] [--limit <n>] [--json]`

Lists batches newest first with counts and per-item status summary.

### `scm-agent batch show <batch-id> [--json]`

Shows the batch, item statuses, reasons, run IDs, and Draft PR links.

### `scm-agent batch run <batch-id>`

Executes a queued batch, or resumes a non-terminal batch, through the batch executor. Intended for
deterministic validation and external schedulers; `scheduler run` invokes the executor
automatically after each tick. Exits `0` when the batch reaches `completed` or `skipped`, and `6`
when it reaches `partial` or `failed`.

### `scm-agent batch cancel <batch-id> [--item <owner/name>]`

Cancels a queued or running batch, or one repository item. Records the actor, time, and reason.
Running work stops on a best-effort basis.

## Scheduler Commands

### `scm-agent scheduler run [--poll-seconds <n>]`

Runs the scheduler loop. Acquires the scheduler lease, ticks every `poll-seconds` (default 30),
refreshes the lease, and shuts down gracefully. Exits `7` if it cannot acquire the lease.

### `scm-agent scheduler tick [--now <ISO-8601>]`

Performs one idempotent tick. `--now` is intended for tests and deterministic operations; without
it, the current time is used. Prints a summary of batches created, skipped, and items created.

## Safety Contract

- There is no `merge`, `auto-merge`, `ready`, or upstream-write command.
- Scheduling never bypasses the Draft-PR/human-merge gate or the existing guardrails.
- `schedule run-now` is recorded as a manual trigger and still uses the same run workflow.
- `batch cancel` never merges or closes a Draft PR; it only stops or marks the batch item.
- All mutating commands record automation audit events.
