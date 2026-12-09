# Fleet Diagnostics Contract

**Feature**: `005-onboarding-diagnostics`

## Scope

`repo doctor --group <name>` assesses every repository in an existing group. Each repository gets
its own readiness report; the request returns a fleet summary.

## Per-Repository Behavior

- Resolve the group and its active repositories in a deterministic order (group membership order,
  then repository identity).
- Assess each repository independently with the same check catalog and policy as a single
  repository.
- A missing, inactive, or unauthorized repository produces an `unavailable` report with a reason
  and does not stop the remaining repositories.
- One repository may appear at most once.
- Repositories beyond the configured maximum are reported as skipped with a reason.

## Fleet Summary

```json
{
  "diagnostic_id": "uuid",
  "scope": "group",
  "group": "nightly",
  "overall_status": "blocked",
  "started_at": "2026-12-10T12:00:00Z",
  "finished_at": "2026-12-10T12:02:00Z",
  "duration_seconds": 120,
  "counts": {
    "total": 12,
    "ready": 7,
    "ready_with_warnings": 2,
    "blocked": 2,
    "unavailable": 1
  },
  "reports": [],
  "caveat": "Preflight assessment only. A dry-run is required to verify candidate selection and validation.",
  "remote_side_effects": false
}
```

Rules:

- `ready + ready_with_warnings + blocked + unavailable = total`.
- `total` equals the number of per-repository reports, including unavailable reports.
- The fleet overall status is `blocked` if any repository is blocked, otherwise `unavailable` if all
  are unavailable, otherwise `ready_with_warnings` if any warning, otherwise `ready`.
- Reports are ordered deterministically.
- The summary includes `remote_side_effects: false`.

## Human Output

```text
Fleet diagnostic: nightly
Overall: BLOCKED
Repositories: 12
Ready: 7  Warnings: 2  Blocked: 2  Unavailable: 1

BLOCKED  acme/a   No checks discovered
BLOCKED  acme/b   Inconsistent lockfile
WARN     acme/c   Active run exists
READY    acme/d
...
```

Each blocked or warning entry includes the first blocking/warning reason and points to the full
report.

## Failure Isolation

- Access failure for one repository does not abort the fleet.
- Timeout or rate limit for one repository marks it unavailable and continues.
- An unexpected internal error for one repository is captured as an `unavailable` report with a safe
  reason; the rest continue.
- The fleet request fails only when the group itself is missing or empty.

## Concurrency and Time Budget

- Repositories may be assessed with bounded concurrency, but results preserve deterministic order.
- The configured diagnostic timeout applies per repository.
- A fleet time budget may mark remaining repositories as skipped/unavailable with a reason.
- Diagnostics do not take the per-repository run lock; they are read-only and may observe an active
  run as a warning.

## No Delivery

- A fleet diagnostic creates no runs, candidates, branches, commits, pushes, forks, pull requests,
  reviews, or configuration changes.
- A ready repository is not authorized for delivery by the diagnostic.
- A subsequent manual, scheduled, or dry-run request is required.
