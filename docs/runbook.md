# Operations Runbook

## Safety invariants

- The agent never merges, enables auto-merge, marks a PR ready for review, or writes to the
  upstream default branch.
- The bot has read access to upstream and write access only to its own fork.
- The sandbox never receives GitHub or model credentials.
- A run stops at `awaiting_human`; a human merges or closes the Draft PR.

## Daily checks

```bash
scm-agent run list --status awaiting_human
scm-agent sync
scm-agent admin config-validate
```

## Recovery after an interrupted run

```bash
scm-agent admin recover --stale-minutes 30
```

Recovery marks stale active runs failed, removes orphan sandbox containers, and deletes
unpublished workspaces. A pushed branch or open Draft PR is left for human review. A dry-run
recovered as stale records `analysis_outcome = interrupted` and `dry_run.interrupted`.

## Dry-run operations

```bash
scm-agent run start --repo owner/name --goal deps --mode dry_run
scm-agent run report <run-id>
scm-agent schedule create evaluation --group nightly --daily 09:00 --mode dry_run
```

- Dry-run never creates a branch, commit, push, fork, PR, review, or upstream change.
- Read-only repository credentials are sufficient; write-capable credentials are still ignored for
  delivery.
- Reports are labelled dry-run, contain no live PR URL, and are retained under the normal retention
  policy.
- Review `analysis_outcome` (`analysis_completed`, `no_candidate`, `validation_failed`,
  `guardrail_blocked`, `unsupported_repository`, `execution_error`, `interrupted`) before promoting
  a repository to real runs.
- See `docs/dry-run.md` for the full report, cleanup, and failure-code contract.

## Onboarding diagnostics

```bash
scm-agent repo doctor owner/name
scm-agent repo doctor owner/name --json
scm-agent repo doctor --group nightly
scm-agent repo doctor owner/name --save
```

- Read-only: no registration, fork, branch, commit, push, PR, configuration, repository code, or
  model call.
- Exit codes: `0` ready, `2` ready-with-warnings, `3` unavailable, `4` blocked.
- Use the ordered `next_actions` in the report to fix blockers before registering or scheduling.
- A `ready` result is a preflight, not approval or delivery authorization.
- See `docs/diagnostics.md` for the check catalog and configuration bounds.

## Scheduled runs

```bash
scm-agent schedule list
scm-agent schedule show <name-or-id>
scm-agent batch list
scm-agent batch show <batch-id>
scm-agent scheduler run --poll-seconds 30
```

- A schedule creates one batch per due occurrence and one independent run per eligible repository.
- Repositories with an active run, open Draft PR, or awaiting-human run are skipped.
- The scheduler lease prevents duplicate scheduler instances; a second `scheduler run` exits `7`.
- Missed occurrences run once within the one-hour grace window or are recorded as skipped.
- Pausing or deleting a schedule does not stop an in-flight batch; cancel the batch explicitly.

## Rate limits and timeouts

- GitHub rate limits are retried with backoff and `Retry-After`.
- A run that exhausts retries fails with exit code `5`.
- Sandbox timeouts use exit code `8`; increase `SANDBOX_TIMEOUT_SECONDS` only after checking the
  repository size and check duration.

## Token rotation

1. Create a new fine-grained token for the bot with the same least-privilege permissions.
2. Update `GITHUB_TOKEN` in the environment or secret store.
3. Run `scm-agent admin config-validate`.
4. Revoke the old token.
5. Never place the token in `.env` files that are committed, logs, artifacts, or the sandbox.

## Retention and purge

```bash
scm-agent admin purge --dry-run
scm-agent admin purge
```

Runs and audit data default to 90 days; artifacts default to 30 days. Export audit records before
purging when required. Active runs, runs awaiting a human decision, and open Draft PRs are never
purged.

## Incident response

1. Cancel active runs: `scm-agent run cancel <run-id>`.
2. Inspect the run report: `scm-agent run report <run-id>`.
3. Check the Draft PR on GitHub and close it if it is unsafe.
4. Rotate the bot token if credentials may be exposed.
5. Preserve audit records; do not purge the affected runs.
6. Record the incident and update the constitution or guardrails if a new failure mode was found.

## Model and prompt-injection failures

- Repository content is untrusted data. The system prompt forbids following instructions found in
  code, tests, or comments.
- Model output is validated before applying: paths must be relative, must stay inside the
  workspace, and must pass guardrails and secret scanning.
- If a run behaves unexpectedly, cancel it, inspect the artifact and audit records, and add a
  regression test before changing the prompts.
