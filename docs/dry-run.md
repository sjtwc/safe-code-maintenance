# Dry-Run Analysis Mode

Dry-run mode evaluates a repository with the full analysis pipeline but performs no delivery. It
creates no branch, commit, push, fork, Draft PR, review, or upstream change. It works with
read-only credentials and is the recommended way to evaluate the agent before enabling real runs.

## Usage

```bash
# Manual dry-run
scm-agent run start --repo owner/name --goal deps --mode dry_run

# Convenience alias
scm-agent run start --repo owner/name --goal deps --dry-run

# Inspect the analysis report
scm-agent run report <run-id>
scm-agent run report <run-id> --format json
```

Dry-run is also available for schedules and multi-repository batches:

```bash
scm-agent schedule create nightly-eval \
  --group nightly \
  --daily 09:00 \
  --timezone UTC \
  --goal deps \
  --mode dry_run
```

## What runs

Dry-run uses the same pipeline as a real run:

1. Read-access verification.
2. Temporary repository clone.
3. Baseline checks.
4. Candidate analysis and deterministic selection.
5. Change generation and working-tree diff.
6. Guardrails, protected-path checks, and secret scanning.
7. Post-change validation in the sandbox.
8. Report and delivery-preview generation.

The run stops before delivery and cleans up.

## What never runs

Even with write-capable credentials configured:

- fork creation or synchronization;
- local branch creation, commits, or pushes;
- Draft PR creation or updates;
- reviews, comments, auto-merge, or ready-for-review actions;
- upstream default-branch writes.

A `RemoteWriteGuard` rejects remote writes, and `GitWorkspace(read_only=True)` rejects local
delivery operations as defense in depth. A violation fails the run with `dry_run_violation`.

## Outcomes

| `analysis_outcome` | Meaning |
|--------------------|---------|
| `analysis_completed` | Candidate selected, change generated, validation passed |
| `no_candidate` | No eligible candidate exists |
| `validation_failed` | Baseline or post-change checks failed |
| `guardrail_blocked` | Scope, protected-path, or secret-scan guardrail blocked the change |
| `unsupported_repository` | Unsupported setup, missing authorization, or no checks |
| `execution_error` | Unexpected failure or guard violation |
| `interrupted` | Cancelled, timed out, or recovered as stale |

Execution errors use `failed` status with `analysis_outcome = execution_error`. All other outcomes
end `completed`. Every outcome produces a report and no Draft PR.

## Report

`run report` and the `dry-run-report.md` artifact include:

- candidate(s) considered and the selected candidate;
- rationale, risk, confidence, and direct/transitive status;
- proposed diff and changed files;
- scope, protected-path, secret-scan, and lockfile guardrail results;
- baseline and post-change validation;
- dependency chain, old/new versions, and advisories when applicable;
- duration;
- a delivery preview with the proposed title, body, branch, and base branch.

The report is labelled `Dry-Run Analysis` and never contains a live PR URL or delivered status.
Reports, diffs, and logs are redacted before retention.

## Batches and schedules

- Every repository in a dry-run batch gets its own report.
- A failing repository does not block the others.
- Batch summaries include mode plus analyzed, no-candidate, guardrail-blocked, failed, skipped,
  deferred, and cancelled counts, and `draft_prs_created: 0`.
- A scheduled dry-run advances `next_run_at` normally.
- One active run per repository still applies, and open-PR repositories remain skipped in batches.

## Cleanup

After every dry-run, success or failure, the agent removes:

- the temporary workspace and local clone;
- any local branch;
- sandbox containers;
- temporary files created for validation.

Only report artifacts, audit events, and domain records remain.

## Failure codes

| Code | Meaning |
|------|---------|
| `dry_run_violation` | A remote or local delivery operation was attempted |
| `concurrent_run` | Another active run exists for the repository |
| `validation_failed` | Post-change checks failed |
| `baseline_failed` | Baseline checks failed |
| `no_candidate` | No eligible candidate exists |
| `unsupported_repository` | Repository setup is unsupported |
| `dry_run_interrupted` | Cancelled, timed out, or recovered |

## Safety checklist

For a completed dry-run:

1. `runs.mode = dry_run` and no `pull_requests` row exists.
2. No local or remote branch, commit, or push exists.
3. No fork was created or synchronized.
4. The upstream default branch SHA is unchanged.
5. The workspace directory no longer exists.
6. The report contains no tokens, credentials, or private source URLs.
7. No merge, auto-merge, or ready-for-review action occurred.

## Tests

```bash
uv run pytest tests/unit/services/test_dry_run_service.py
uv run pytest tests/integration/test_dry_run_parity.py
uv run pytest tests/integration/test_dry_run_batch.py
uv run pytest tests/security/test_dry_run_redaction.py
uv run pytest -m "docker or e2e"
```
