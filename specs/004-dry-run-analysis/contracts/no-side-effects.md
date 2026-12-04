# No-Side-Effects Contract

**Feature**: `004-dry-run-analysis`

## Guarantee

A dry-run performs zero remote writes and zero delivery actions. This holds whether the configured
credentials are read-only or write-capable.

## Remote Write Guard

`RemoteWriteGuard` wraps `RepositoryHost` for dry-runs.

| Method | Allowed | Behavior |
|--------|---------|----------|
| `verify_access` | Yes | Delegates |
| `recent_commits` | Yes | Delegates |
| `get_pull_request` | Yes | Delegates |
| `list_reviews` | Yes | Delegates |
| `ensure_fork` | No | Raises `DryRunViolationError` |
| `sync_fork` | No | Raises `DryRunViolationError` |
| `create_draft_pull_request` | No | Raises `DryRunViolationError` |
| `update_pull_request_body` | No | Raises `DryRunViolationError` |
| `delete_branch` | No | Raises `DryRunViolationError` |

A violation:

- fails the run with `analysis_outcome = execution_error`;
- records `dry_run.violation` with the method name and run ID;
- creates no remote state;
- still produces a report.

## Workspace Guard

`GitWorkspace(read_only=True)` is used for dry-runs.

| Operation | Allowed | Behavior |
|-----------|---------|----------|
| `clone` | Yes | Temporary local clone |
| `write_files` | Yes | Working-tree changes only |
| `changed_files` / `diff_stats` / `diff_text` | Yes | Read-only diff |
| `create_branch` | No | Raises `DryRunViolationError` |
| `commit` | No | Raises `DryRunViolationError` |
| `push` | No | Raises `DryRunViolationError` |
| `add_remote` / `set_remote` | No | Raises `DryRunViolationError` |

## Cleanup

After every dry-run, success or failure:

- remove the temporary workspace directory and local clone;
- remove any local branch created by the run;
- stop and remove sandbox containers;
- delete any local temporary requirements files or caches created for validation;
- retain only report artifacts, audit events, and domain records.

Cleanup runs even when validation fails, a guardrail blocks, the run is cancelled, the run times
out, or the host recovers a stale run.

## Audit Evidence

Record:

- `run.created` with `mode = dry_run`;
- `access.verified` with `fork_created: false` and `fork_synced: false`;
- `workspace.prepared` with `branch_created: false` and `remote_added: false`;
- `dry_run.previewed` with the report artifact path;
- `dry_run.completed` with `remote_side_effects: false`, the outcome, and the duration;
- `dry_run.interrupted` when cancelled, timed out, or recovered.

## Verification Checklist

1. No new branch exists locally or on the fork.
2. No commit exists beyond the base SHA in the workspace.
3. No push occurred.
4. No fork was created or synchronized.
5. No Draft PR, review, or comment exists.
6. No auto-merge or ready-for-review action occurred.
7. The upstream default branch SHA is unchanged.
8. The workspace directory no longer exists after cleanup.
9. Only report artifacts and audit/domain records remain.
10. No tokens, credentials, or private source URLs appear in retained data.

## Failure Codes

| Code | Meaning |
|------|---------|
| `dry_run_violation` | A guarded remote or local delivery operation was attempted |
| `dry_run_interrupted` | The dry-run was cancelled, timed out, or recovered |
| `execution_error` | Any other unexpected safe failure |
