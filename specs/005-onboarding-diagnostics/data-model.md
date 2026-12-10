# Data Model: Onboarding Diagnostics Mode

**Feature**: `005-onboarding-diagnostics`
**Date**: 2026-12-10

## Overview

A diagnostic request produces one repository readiness report built from an ordered set of checks.
The report is retained as redacted JSON with an audit trail. Diagnostics never create run,
candidate, change-set, validation, or pull-request records. Fleet requests produce one report per
repository plus an in-memory summary.

## Enumerations

### DiagnosticScope

`repository`, `group`.

### DiagnosticStatus

`ready`, `ready_with_warnings`, `blocked`, `unavailable`.

### DiagnosticSeverity

`info`, `warning`, `blocking`.

### DiagnosticCheckStatus

`pass`, `warn`, `fail`, `skip`.

### DiagnosticActor

`human`, `system`.

### Existing enums reused

`ActorType`, `RunStatus`, `CandidateKind`, `RunMode`.

## Entity Relationship Diagram

```mermaid
erDiagram
    repository_connections ||--o{ diagnostic_runs : "targets"
    repository_groups ||--o{ diagnostic_runs : "targets"
    diagnostic_runs ||--o{ diagnostic_audit_events : "records"
```

## Domain Entities

### DiagnosticRequest

The input to one diagnostic.

| Field | Type | Rules |
|-------|------|-------|
| `scope_type` | DiagnosticScope | `repository` or `group` |
| `repository_id` | string or null | Required for repository scope |
| `owner` / `name` | string or null | Required for an unregistered repository |
| `group_id` | string or null | Required for group scope |
| `goal` | string | `auto`, `deps`, or `bug` |
| `check_commands` | list of strings | Optional; overrides discovery for registered or supplied checks |
| `requested_by` | string | Actor identity |
| `save` | boolean | Whether to retain a report |

Rules:

- Exactly one of repository identity or group identity is provided.
- Repository identity is `owner/name`; it does not need to be registered.
- Group scope requires an existing group.

### DiagnosticCheck

One readiness criterion.

| Field | Type | Rules |
|-------|------|-------|
| `id` | string | Stable identifier; unique within a report |
| `title` | string | Human-readable label |
| `severity` | DiagnosticSeverity | `info`, `warning`, or `blocking` |
| `status` | DiagnosticCheckStatus | `pass`, `warn`, `fail`, or `skip` |
| `reason` | string | Required for every non-pass result |
| `remediation` | string or null | Required for `warn` and `fail` |
| `details` | object | Optional structured evidence, redacted |

Rules:

- `fail` requires `severity = blocking` or `severity = warning`; a warning-level fail produces a
  warning result.
- `skip` requires a reason naming the prerequisite that prevented the check.
- `warn` and `fail` require non-empty remediation.
- Details must not contain tokens, credentials, or private source URLs.

### RepositoryDiagnostic

The per-repository result.

| Field | Type | Rules |
|-------|------|-------|
| `id` | string | UUID |
| `diagnostic_id` | string | FK to the persisted diagnostic request |
| `owner` / `name` | string | Repository identity |
| `default_branch` | string or null | Observed branch |
| `registered` | boolean | Whether the repository is registered |
| `status` | DiagnosticStatus | Aggregated overall status |
| `checks` | list of DiagnosticCheck | Ordered by catalog |
| `duration_seconds` | integer | `>= 0` |
| `started_at` / `finished_at` | timestamp | ISO 8601 UTC |
| `caveat` | string | Must state that the result is preflight only |

Rules:

- The report contains at least the `access` check.
- `blocked` requires at least one `fail` check with `severity = blocking`.
- `ready_with_warnings` requires at least one `warn`/warning-level `fail` and no blocking failure.
- `unavailable` requires a failed `access` check or an external timeout/authorization failure.
- `ready` requires no warnings or blocking failures.
- Check IDs are unique and ordered.
- The caveat is always present.

### FleetDiagnosticSummary

The group result.

| Field | Type | Rules |
|-------|------|-------|
| `diagnostic_id` | string | Shared request ID |
| `group_id` | string | Existing group |
| `reports` | list of RepositoryDiagnostic | One per repository |
| `ready_count` | integer | `>= 0` |
| `warning_count` | integer | `>= 0` |
| `blocked_count` | integer | `>= 0` |
| `unavailable_count` | integer | `>= 0` |
| `duration_seconds` | integer | `>= 0` |

Rules:

- `ready_count + warning_count + blocked_count + unavailable_count = len(reports)`.
- A missing, inactive, or unauthorized repository produces an `unavailable` report and does not
  stop the others.
- The summary is deterministic for the same group and repository state.

## Tables

### diagnostic_runs

One row per diagnostic request.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `scope_type` | TEXT | Not null; `CHECK (scope_type IN ('repository','group'))` |
| `repository_id` | TEXT | Nullable, FK `repository_connections(id)` |
| `group_id` | TEXT | Nullable, FK `repository_groups(id)` |
| `target_label` | TEXT | Not null; `owner/name` or group name |
| `goal` | TEXT | Not null; `CHECK (goal IN ('auto','deps','bug'))` |
| `status` | TEXT | Not null; enum `DiagnosticStatus` |
| `started_at` | TEXT | Not null, ISO 8601 UTC |
| `finished_at` | TEXT | Nullable, ISO 8601 UTC |
| `duration_seconds` | INTEGER | Not null, `CHECK (duration_seconds >= 0)` |
| `report_json` | TEXT | Not null; redacted single-repository or fleet report |
| `created_at` | TEXT | Not null, ISO 8601 UTC |

Constraints and indexes:

- `CHECK ((scope_type = 'repository' AND group_id IS NULL) OR
  (scope_type = 'group' AND group_id IS NOT NULL AND repository_id IS NULL))`
- `repository_id` is null for a repository that is not registered; the report records the observed
  registration state instead.
- `CREATE INDEX ix_diagnostic_runs_created ON diagnostic_runs(created_at);`
- `CREATE INDEX ix_diagnostic_runs_repository ON diagnostic_runs(repository_id);`
- `CREATE INDEX ix_diagnostic_runs_group ON diagnostic_runs(group_id);`

### diagnostic_audit_events

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | INTEGER | Primary key, autoincrement |
| `diagnostic_id` | TEXT | Not null, FK `diagnostic_runs(id)` ON DELETE CASCADE |
| `action` | TEXT | Not null; `diagnostic.started`, `diagnostic.completed`, `diagnostic.failed`, `diagnostic.unavailable` |
| `actor_type` | TEXT | Not null; `human` or `system` |
| `actor_id` | TEXT | Not null |
| `occurred_at` | TEXT | Not null, ISO 8601 UTC |
| `details_json` | TEXT | Not null, default `'{}'` |

Indexes:

- `CREATE INDEX ix_diagnostic_audit_diagnostic ON diagnostic_audit_events(diagnostic_id, occurred_at);`

### Existing tables reused

- `repository_connections` supplies registration state and configured checks.
- `repository_groups` and `repository_group_members` supply fleet scope.
- `runs` supplies active-run state.
- `pull_requests` supplies open-PR state.
- No run, candidate, change-set, validation, guardrail, artifact, or pull-request row is created for
  a diagnostic.

## Diagnostic Lifecycle

| Stage | Event | Result |
|-------|-------|--------|
| Request | `diagnostic.started` | Request recorded with scope, goal, actor, and start time |
| Access | `access` check | Read access and default branch resolved |
| Clone | internal | Temporary read-only clone of the default branch |
| Checks | ordered catalog | Each check produces pass/warn/fail/skip |
| Aggregate | internal | Overall status computed |
| Persist | `diagnostic.completed` | Redacted report and audit stored when retention applies |
| Cleanup | internal | Workspace removed; no remote state changed |
| Unavailable | `diagnostic.unavailable` | Access/timeout failure recorded without claiming unsuitability |
| Failure | `diagnostic.failed` | Unexpected internal failure recorded safely |

## Validation Rules

- A diagnostic MUST NOT create or modify a registration, run, pull request, branch, commit, fork,
  configuration value, or upstream state.
- The workspace MUST be removed after success, failure, timeout, or interruption.
- The report MUST contain only redacted values.
- The overall status MUST follow the aggregation order in `research.md`.
- Every `warn` and `fail` MUST include remediation.
- Every `skip` MUST name its prerequisite.
- A family of reports from one fleet request MUST share the diagnostic ID.
- One repository may appear at most once in a fleet report.
- The diagnostic result MUST include the preflight caveat.
- The diagnostic MUST NOT be treated as approval or authorization to deliver.

## Retention

- `diagnostic_runs` follows the existing 90-day retention policy.
- `diagnostic_audit_events` follows the same retention and cascades with the diagnostic.
- `--save` report artifacts follow the existing artifact retention policy.
- Redaction is applied before persistence; no raw secrets or private URLs are retained.

## Mapping to Specification Entities

| Specification entity | Storage |
|----------------------|---------|
| Diagnostic Request | `diagnostic_runs` scope, target, goal, timing |
| Diagnostic Check | `report_json.checks[]` |
| Diagnostic Finding | `report_json.checks[]` with status/severity/reason/remediation |
| Repository Readiness Report | `diagnostic_runs.report_json` for repository scope |
| Fleet Readiness Summary | `diagnostic_runs.report_json` for group scope plus derived counts |
| Diagnostic Audit Event | `diagnostic_audit_events` |
