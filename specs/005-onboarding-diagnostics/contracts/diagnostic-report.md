# Diagnostic Report Contract

**Feature**: `005-onboarding-diagnostics`

## Invocation

```bash
scm-agent repo doctor owner/name
scm-agent repo doctor owner/name --goal deps --check "pytest -q"
scm-agent repo doctor owner/name --json
scm-agent repo doctor --group nightly
```

The command works whether or not the repository is registered.

## Human-Readable Output

```text
Onboarding diagnostic: owner/name
Overall: BLOCKED
Started: 2026-12-10T12:00:00Z
Duration: 12s

PASS  access             Read access and default branch resolved
PASS  registration       Repository is not registered (assessment is read-only)
WARN  active_work        An active run exists; a new run will wait
FAIL  checks             No checks discovered
      Fix: add a tests directory or pass --check "pytest -q"
PASS  dependencies       uv.lock is consistent with pyproject.toml
PASS  configuration      Repository and model configuration present
INFO  readiness_caveat   Preflight only; dry-run verifies analysis and validation

Next actions:
1. Add or configure at least one check.
2. Re-run the diagnostic after the fix.
```

The human output MUST show the overall status, each check in catalog order, the reason for every
non-pass, and the ordered next actions.

## JSON Output

```json
{
  "diagnostic_id": "uuid",
  "mode": "onboarding_diagnostic",
  "scope": "repository",
  "target": "owner/name",
  "goal": "auto",
  "overall_status": "blocked",
  "started_at": "2026-12-10T12:00:00Z",
  "finished_at": "2026-12-10T12:00:12Z",
  "duration_seconds": 12,
  "registered": false,
  "default_branch": "main",
  "checks": [
    {
      "id": "checks",
      "title": "Discoverable checks",
      "severity": "blocking",
      "status": "fail",
      "reason": "No checks discovered",
      "remediation": "Add a tests directory or pass --check \"pytest -q\"",
      "details": {}
    }
  ],
  "next_actions": [
    "Add or configure at least one check.",
    "Re-run the diagnostic after the fix."
  ],
  "caveat": "Preflight assessment only. A dry-run is required to verify candidate selection and validation.",
  "remote_side_effects": false
}
```

## Required Fields

- `diagnostic_id`, `mode`, `scope`, `target`, `goal`
- `overall_status` (`ready`, `ready_with_warnings`, `blocked`, `unavailable`)
- `started_at`, `finished_at`, `duration_seconds`
- `registered`, `default_branch`
- `checks[]` with `id`, `title`, `severity`, `status`, `reason`, `remediation`, `details`
- `next_actions[]`
- `caveat`
- `remote_side_effects: false`

## Exit Codes

| Exit code | Meaning |
|-----------|---------|
| `0` | `ready` |
| `2` | `ready_with_warnings` |
| `3` | `unavailable` (not found, unauthorized, timeout) |
| `4` | `blocked` |

`--json` uses the same exit codes.

## Overall Status

| Status | Meaning |
|--------|---------|
| `ready` | All checks pass; no warnings or blocking findings |
| `ready_with_warnings` | No blocking findings, at least one warning |
| `blocked` | At least one blocking finding |
| `unavailable` | The repository could not be assessed |

## Next Actions

- Ordered by check catalog order.
- One action per non-pass, derived from remediation.
- Duplicate remediation text is collapsed.
- The list is empty for `ready`.

## Caveat

Every report MUST state that:

- it is a read-only preflight;
- it does not execute repository code or run the model;
- it does not guarantee a candidate or passing validation;
- a dry-run is required to verify the actual change;
- a `ready` result is not approval or authorization to deliver.

## `--save`

- Writes a redacted `diagnostic-report.md` and the JSON report to the configured artifact location,
  associated with the diagnostic ID.
- Does not create a run or pull request.
- Uses the existing artifact retention policy.

## Redaction

- Tokens, credentials, private URLs, and secret values are removed before output or persistence.
- Secret findings name the file and detector, never the value.
- Raw clone content is never persisted.
