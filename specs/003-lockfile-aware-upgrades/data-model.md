# Data Model: Lockfile-Aware Dependency Upgrades

**Feature**: `003-lockfile-aware-upgrades`
**Date**: 2026-12-03

## Overview

Lockfile-aware upgrades extend the existing candidate, change-set, validation, and guardrail
records. A dependency snapshot captures the resolved graph before and after the selected upgrade.
Dependency changes capture each package-level difference and its classification. Raw lockfile
diffs and validation logs remain filesystem artifacts.

## Enumerations

### DependencyManager

`uv`, `poetry`.

### LockfileFormat

`uv_lock`, `poetry_lock`.

### DependencyKind

`direct`, `transitive`.

### ChangeReason

`security`, `outdated`.

### ChurnClass

`target`, `required_transitive`, `unrelated`.

### UpgradeOutcome

`selected`, `rejected_no_compatible_version`, `rejected_constraint`, `rejected_churn`,
`rejected_source_change`, `rejected_target_mismatch`, `rejected_validation`.

### RiskLevel

Reuse `low`, `medium`, `high`.

### ValidationPhase / ValidationStatus

Reuse the existing run validation values.

## Entity Relationship Diagram

```mermaid
erDiagram
    runs ||--o| dependency_snapshots : "captures"
    candidates ||--o| dependency_snapshots : "selected"
    dependency_snapshots ||--o{ dependency_changes : "contains"
    guardrail_snapshots ||--o| dependency_snapshots : "bounds"
    runs ||--o{ artifacts : "stores"
```

## Tables

### dependency_snapshots

A resolved dependency graph captured for the selected lockfile-aware candidate.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `run_id` | TEXT | Not null, unique, FK `runs(id)` ON DELETE CASCADE |
| `candidate_id` | TEXT | Not null, FK `candidates(id)` |
| `manager` | TEXT | Not null; `CHECK (manager IN ('uv','poetry'))` |
| `tool_version` | TEXT | Not null |
| `lockfile_format_version` | TEXT | Not null |
| `manifest_path` | TEXT | Not null |
| `lockfile_path` | TEXT | Not null |
| `package_count` | INTEGER | Not null, `CHECK (package_count >= 0 AND package_count <= 2000)` |
| `before_json` | TEXT | Not null; resolved graph before the change |
| `after_json` | TEXT | Nullable; resolved graph after a successful upgrade |
| `created_at` | TEXT | Not null, ISO 8601 UTC |

Indexes and constraints:

- `UNIQUE (run_id)` — one selected lockfile candidate per run.
- `UNIQUE (run_id, candidate_id)`.
- `CHECK (manifest_path <> '' AND lockfile_path <> '')`.
- `CREATE INDEX ix_dependency_snapshots_run ON dependency_snapshots(run_id);`

### dependency_changes

One package-level difference in a dependency snapshot.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `snapshot_id` | TEXT | Not null, FK `dependency_snapshots(id)` ON DELETE CASCADE |
| `package` | TEXT | Not null |
| `kind` | TEXT | Not null; `CHECK (kind IN ('direct','transitive'))` |
| `old_version` | TEXT | Nullable |
| `new_version` | TEXT | Nullable |
| `source` | TEXT | Nullable; sanitized source identifier |
| `reason` | TEXT | Not null; `CHECK (reason IN ('security','outdated'))` |
| `risk` | TEXT | Not null; `CHECK (risk IN ('low','medium','high'))` |
| `chain_json` | TEXT | Not null, default `'[]'`; direct/transitive dependency chain |
| `churn_class` | TEXT | Not null; `CHECK (churn_class IN ('target','required_transitive','unrelated'))` |
| `outcome` | TEXT | Not null; enum `UpgradeOutcome` |
| `created_at` | TEXT | Not null, ISO 8601 UTC |

Indexes and constraints:

- `UNIQUE (snapshot_id, package, old_version, new_version)`.
- `CHECK (old_version IS NOT NULL OR new_version IS NOT NULL)`.
- `CHECK (churn_class <> 'unrelated' OR outcome LIKE 'rejected_%')` — unrelated churn cannot be
  selected.
- `CREATE INDEX ix_dependency_changes_snapshot ON dependency_changes(snapshot_id);`
- `CREATE INDEX ix_dependency_changes_package ON dependency_changes(package);`

### guardrail_snapshots extension

Add lockfile-specific columns to the existing table:

| Column | Type | Constraints |
|--------|------|-------------|
| `max_lockfile_packages` | INTEGER | Nullable; `CHECK (max_lockfile_packages IS NULL OR max_lockfile_packages > 0)` |
| `max_lockfile_lines` | INTEGER | Nullable; `CHECK (max_lockfile_lines IS NULL OR max_lockfile_lines > 0)` |
| `max_lockfile_size_mb` | INTEGER | Nullable; `CHECK (max_lockfile_size_mb IS NULL OR max_lockfile_size_mb > 0)` |

The existing `policy_json` remains the source of the full policy snapshot.

### Existing tables

- `candidates.evidence_json` stores the lockfile strategy, manager, target version, and snapshot
  identifier for report rendering.
- `change_sets.diff_summary` continues to summarize the manifest/lockfile diff.
- `validation_results.checks_json` records lockfile installation and configured checks.
- `artifacts` stores raw lockfile diffs and validation logs.
- `audit_events` records the dependency upgrade selection, application, and validation actions.

## Relationships

- One run has at most one dependency snapshot.
- A dependency snapshot references the selected candidate.
- A dependency snapshot has many dependency changes.
- A run has one guardrail snapshot with lockfile limits.
- Artifacts belong to the run and may hold raw diffs/logs.

Deleting a run cascades its dependency snapshot and changes. Candidate deletion is restricted while
a snapshot references it.

## Dependency Upgrade Lifecycle

| Stage | Event | Result |
|-------|-------|--------|
| Detection | `dependency.detected` | manager, manifest, lockfile, format version recorded |
| Consistency | `dependency.checked` | pass or fail; fail stops the run |
| Candidate selection | `dependency.selected` | one target package/version, reason, risk, chain |
| Application | `dependency.applied` | manifest/lockfile regenerated by the declared tool |
| Diff classification | `dependency.diffed` | target, required-transitive, unrelated classification |
| Target verification | `dependency.verified` | resolved target matches the candidate or rejection |
| Validation | `dependency.validated` | lockfile install and checks pass or fail |
| Reporting | `dependency.reported` | snapshot/changes exposed in the run report |

Blocked outcomes (unsupported format, inconsistency, no compatible version, resolution conflict,
tool failure, target mismatch, unrelated churn, source change, validation failure, missing checks)
end the run without a Draft PR.

## Validation Rules

- Supported managers are exactly `uv` and `poetry`.
- Manifest and lockfile paths MUST be relative to the repository root and MUST be non-empty.
- `package_count` MUST NOT exceed 2,000.
- A snapshot MUST reference a candidate in the same run.
- The selected candidate MUST resolve to exactly one target package/version.
- `churn_class = 'unrelated'` MUST NOT have a selected outcome.
- Source changes, format-version changes, and unrelated package additions/removals MUST be
  rejected.
- Lockfile package/line/size limits are enforced separately from source-file limits.
- Raw lockfile content and source URLs MUST be sanitized and credentials redacted before storage.
- A snapshot MUST NOT be created for an unsupported or inconsistent lockfile.
- One active run per repository still applies; no separate concurrency rule is added.

## Retention

- Dependency snapshots and changes follow the existing 90-day run retention.
- Raw lockfile diffs and validation logs follow the existing artifact retention.
- Reports retain the structured evidence until the run is purged.

## Mapping to Specification Entities

| Specification entity | Storage |
|----------------------|---------|
| Dependency Manifest | `dependency_snapshots.manifest_path` and `before_json` metadata |
| Lockfile | `dependency_snapshots.lockfile_path`, `lockfile_format_version`, `before_json`/`after_json` |
| Resolved Dependency | `before_json`/`after_json` graph and `dependency_changes` |
| Upgrade Candidate | existing `candidates` plus `dependency_snapshots.candidate_id` |
| Lockfile Change Set | `dependency_changes` plus `change_sets` and artifacts |
| Validation Result | existing `validation_results` and artifacts |
| Upgrade Report | existing run report plus snapshot/change records |
| Lockfile Policy | existing `guardrail_snapshots` plus lockfile limit columns |
