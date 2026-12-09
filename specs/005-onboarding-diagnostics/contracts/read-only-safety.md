# Read-Only Safety Contract

**Feature**: `005-onboarding-diagnostics`

## Guarantee

An onboarding diagnostic is read-only. It never registers a repository, creates or modifies remote
state, changes configuration, executes repository code, or authorizes delivery.

## Allowed Operations

- Resolve repository access and metadata.
- Read registration, active-run, open-PR, and group state.
- Perform a temporary shallow clone of the default branch.
- Read tracked files in the clone.
- Run read-only dependency-tool consistency checks where the tool is available.
- Run secret scanning over tracked text files.
- Read configuration presence.
- Persist a redacted diagnostic report and audit events.
- Write a redacted report artifact only when `--save` is requested.

## Forbidden Operations

| Operation | Behavior |
|-----------|----------|
| Register/update/remove a repository | Rejected; the CLI never calls the mutation path |
| Create/delete a fork | Rejected |
| Create/delete a branch | Rejected |
| Commit or push | Rejected |
| Create/update/close a pull request | Rejected |
| Create a review or comment | Rejected |
| Enable auto-merge or mark ready for review | Rejected |
| Modify configuration or environment | Rejected |
| Run tests, builds, package installs, or repository scripts | Rejected |
| Call the model | Rejected |
| Start the sandbox | Rejected |

A defensive guard wraps mutation-capable adapters during a diagnostic and raises
`DiagnosticReadOnlyError` if a forbidden operation is attempted.

## Workspace and Cleanup

- The clone is created under a diagnostic-specific temporary directory.
- Clone depth is bounded.
- The workspace is removed in a `finally` path after success, failure, timeout, or interruption.
- No diagnostic workspace survives the command.
- No local branch, remote, or commit is created in the diagnostic workspace.

## Redaction

Before persistence or output:

- redact tokens (`ghp_*`, `pypi-*`, bearer tokens);
- redact URL userinfo and secret query parameters;
- redact private source URLs and credentials;
- never include secret values from scanner findings;
- never persist raw clone content, raw logs, or environment values.

## Audit Evidence

Record:

- `diagnostic.started` with scope, target, goal, actor, and mode;
- `diagnostic.completed` with overall status, duration, report reference, and
  `remote_side_effects: false`;
- `diagnostic.unavailable` with the access/timeout reason;
- `diagnostic.failed` with a safe error code and no sensitive detail.

## Verification Checklist

1. The repository registration state is unchanged.
2. No fork exists or changed.
3. No remote or local branch was created.
4. No commit or push occurred.
5. No pull request, review, or comment exists.
6. No auto-merge or ready-for-review action occurred.
7. The upstream default branch SHA is unchanged.
8. No configuration value changed.
9. The diagnostic workspace was removed.
10. Only the redacted report and audit records remain.
11. No tokens, credentials, private URLs, or secret values appear in retained data.
12. A `ready` result did not create authorization for a later delivery.
