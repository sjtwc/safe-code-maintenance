# Diagnostic Checks Contract

**Feature**: `005-onboarding-diagnostics`

## Check Envelope

Every check returns:

```json
{
  "id": "checks",
  "title": "Discoverable checks",
  "severity": "blocking",
  "status": "fail",
  "reason": "No test, lint, or type-check command was discovered.",
  "remediation": "Add a tests directory or configure checks with --check.",
  "details": {}
}
```

- `id` is stable and unique within a report.
- `status` is `pass`, `warn`, `fail`, or `skip`.
- `severity` is `info`, `warning`, or `blocking`.
- `reason` is required for every non-pass.
- `remediation` is required for `warn` and `fail`.
- `details` is optional, structured, and redacted.

## Ordered Catalog

| ID | Title | Default severity | Pass | Warn | Fail |
|----|-------|------------------|------|------|------|
| `access` | Repository access | blocking | Read access and default branch resolved | — | Missing, unauthorized, private without access, or host timeout |
| `registration` | Registration state | info | Registered and active | Registered but inactive | — |
| `active_work` | Active work | warning | No active run or open Draft PR | Active run or open Draft PR exists | — |
| `agent_branches` | Existing agent branches | warning | No `agent/*` branches | One or more `agent/*` branches exist | — |
| `size` | Repository scope | blocking | Tracked lines at or below the limit | Above 80% of the limit | Above the configured maximum |
| `checks` | Discoverable checks | blocking | At least one check discovered or configured | Only a subset of expected checks discovered | No checks discovered or configured |
| `dependencies` | Dependency setup | blocking | Supported manifest or lockfile pair is consistent | Manifest-only path or no lockfile | Unsupported/mixed manager, malformed lockfile, inconsistent pair, missing tool |
| `protected_paths` | Protected paths | info | No protected paths present | — | — (presence is informational; the agent blocks modification at run time) |
| `secrets` | Baseline secrets | blocking | No findings in scanned files | Scan was truncated by the file cap | One or more secrets found |
| `configuration` | Runtime configuration | blocking | Required repository and model configuration present for the goal | Model configuration missing for a `deps` diagnostic | Required repository or model configuration missing for `auto`/`bug` |
| `readiness_caveat` | Preflight caveat | info | Always passes | — | — |

## Check Details

### access

- Uses a read-only repository lookup.
- Failure includes whether the repository was not found, unauthorized, or timed out.
- Failure makes the overall status `unavailable`.

### registration

- `unregistered`: informational; the repository can still be assessed.
- `registered-active`: pass.
- `registered-inactive`: warning with remediation to reactivate or re-add.
- Never changes registration state.

### active_work

- Checks for an active run and an open Draft PR.
- A warning explains that a new run will wait or be skipped.
- Does not cancel or modify existing work.

### agent_branches

- Lists read-only remote branches matching `agent/*`.
- A warning suggests reviewing or cleaning up stale branches.
- Does not delete branches.

### size

- Counts tracked, non-binary files from the read-only clone.
- Excludes workspace/sandbox directories and clone metadata.
- Uses `max_repository_lines` (default 50,000).
- A failed check is blocking and reports the measured value.

### checks

- Uses configured check commands when supplied.
- Otherwise uses the existing check discovery for Python repositories.
- Distinguishes “no checks” from “unsupported repository”.
- Remediation names the `--check` option or the expected test/lint setup.

### dependencies

- Uses the existing dependency detector for uv and Poetry.
- Manifest-only repositories pass with an informational note.
- Lockfile inconsistencies, mixed managers, malformed files, missing tools, and unsupported formats
  fail with a specific reason.
- Never edits a manifest, lockfile, or dependency.

### protected_paths

- Reports present protected directories/files as informational.
- The real run still blocks modifications to protected paths.
- Presence alone does not block onboarding.

### secrets

- Scans tracked text files up to `diagnostic_max_scan_files` (default 2,000).
- A truncated scan is a warning, not a pass.
- Any finding is blocking and names the file and detector type, never the secret value.
- Remediation is to remove or rotate the secret before onboarding.

### configuration

- Checks GitHub token and bot identity presence.
- Checks model and key presence when the goal can require model help (`auto`, `bug`).
- Does not call the model or Docker.
- Missing configuration is blocking for the requested goal.

### readiness_caveat

- Always passes.
- States that the result is a preflight assessment, not a guarantee of a candidate, passing
  validation, or delivery.

## Aggregation

1. If `access` fails or the request cannot be evaluated, overall status is `unavailable`.
2. Else if any `fail` has `severity = blocking`, overall status is `blocked`.
3. Else if any result is `warn` or a `fail` with `severity = warning`, overall status is
   `ready_with_warnings`.
4. Else overall status is `ready`.

Warnings never mask blocking failures.

## Skips

- A check may return `skip` only when a prerequisite failed.
- `skip` includes the prerequisite check ID in `details.prerequisite`.
- `skip` never counts as a pass.
