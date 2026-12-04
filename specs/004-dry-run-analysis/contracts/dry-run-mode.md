# Dry-Run Mode Contract

**Feature**: `004-dry-run-analysis`

## Run Mode

Every run has a `mode` of `real` or `dry_run`. The default is `real`.

```text
scm-agent run start --repo owner/name --mode dry_run
scm-agent run start --repo owner/name --dry-run
```

`--dry-run` is an alias for `--mode dry_run`. Supplying both with conflicting values is a usage
error.

## Allowed Operations

A dry-run performs the same analysis pipeline as a real run:

- verify read access;
- clone the repository into a temporary workspace;
- discover and run baseline checks;
- analyze candidates and select one;
- generate and apply the proposed change to the working tree;
- run guardrails and secret scanning;
- run post-change validation;
- persist candidates, change set, validations, guardrails, audit events, and artifacts.

## Forbidden Operations

A dry-run MUST NOT call any of the following, even when write-capable credentials are configured:

- `RepositoryHost.ensure_fork`
- `RepositoryHost.sync_fork`
- `RepositoryHost.create_draft_pull_request`
- `RepositoryHost.update_pull_request_body`
- `RepositoryHost.delete_branch`
- `GitWorkspace.create_branch`
- `GitWorkspace.commit`
- `GitWorkspace.push`
- `GitWorkspace.set_remote` or any remote mutation
- any auto-merge, ready-for-review, review, or merge action

A guard violation raises `DryRunViolationError` and fails the run with
`analysis_outcome = execution_error`. The run report records the attempted operation.

## Credentials

- Read-only credentials are sufficient and MUST succeed.
- Write-capable credentials MUST NOT enable any remote write in dry-run mode.
- The upstream default branch is never modified.

## State Transitions

| From | Event | To |
|------|-------|----|
| `analyzing` | `dry_run.completed` (no candidate) | `completed` |
| `change_prepared` | `dry_run.completed` (guardrail blocked) | `completed` |
| `validating` | `dry_run.completed` (passed, failed, or blocked) | `completed` |
| `analyzing` / `change_prepared` / `validating` | `run.failed` | `failed` |
| any non-terminal | `run.cancelled` | `abandoned` |

Real runs keep `validation.passed` → `draft_pr_created` → `awaiting_human`.

## Outcomes

| `analysis_outcome` | Meaning |
|--------------------|---------|
| `analysis_completed` | Candidate selected, change generated, validation passed |
| `no_candidate` | No eligible candidate exists |
| `validation_failed` | Baseline or post-change checks failed |
| `guardrail_blocked` | Scope, protected-path, or secret-scan guardrail blocked the change |
| `unsupported_repository` | Repository is unsupported, unauthorized, or has no checks |
| `execution_error` | Unexpected failure, tool error, or guard violation |
| `interrupted` | Cancelled, timed out, or recovered as stale |

## Concurrency

- The existing per-repository active-run lock applies.
- A second dry-run or real run for the same repository is rejected with `concurrent_run`.
- Batch execution skips a repository with an active run instead of failing the batch.

## Parity

For the same repository state, candidate inputs, and configuration, dry-run and real mode MUST
select the same candidate and produce the same proposed diff, guardrail result, and validation
outcome. Only delivery differs.

## Failure Codes

| Code | Meaning |
|------|---------|
| `dry_run_violation` | A remote write was attempted in dry-run mode |
| `concurrent_run` | Another active run exists for the repository |
| `validation_failed` | Post-change checks failed |
| `baseline_failed` | Baseline checks failed |
| `no_candidate` | No eligible candidate exists |
| `unsupported_repository` | Repository setup is unsupported |
| `dry_run_interrupted` | The dry-run was cancelled or recovered |

All failures leave the repository, fork, branches, and pull requests unchanged.
