# Data Model: Scheduled Multi-Repository Runs

**Feature**: `002-scheduled-multi-repo-runs`
**Date**: 2026-12-03

## Overview

Scheduling data extends the existing SQLite domain store. Repository groups and schedules define
what runs and when. Scheduled batches and batch items record each occurrence and each
repository's participation. Automation audit events record operator and scheduler actions. A
single-row scheduler lease prevents duplicate scheduler instances from creating batches.

Existing `runs`, `candidates`, `change_sets`, `pull_requests`, `validation_results`,
`human_decisions`, `audit_events`, `guardrail_snapshots`, and `artifacts` tables are unchanged.

## Enumerations

### ScheduleState

`paused`, `enabled`, `deleted`.

### RecurrenceType

`daily`, `weekly`, `custom`.

### ScopeType

`repository`, `group`.

### BatchStatus

`queued`, `running`, `completed`, `partial`, `failed`, `cancelled`, `skipped`.

Terminal batch statuses: `completed`, `partial`, `failed`, `cancelled`, `skipped`.

### BatchItemStatus

`queued`, `running`, `awaiting_human`, `succeeded`, `failed`, `skipped`, `cancelled`, `deferred`.

Terminal item statuses for batch execution: `awaiting_human`, `succeeded`, `failed`, `skipped`,
`cancelled`, `deferred`.

### BatchTrigger

`scheduled`, `manual`.

### Common Reason Codes

`active_run`, `open_pull_request`, `awaiting_human`, `inactive_repository`,
`unsupported_repository`, `missing_credentials`, `concurrency_limit`, `previous_occurrence_running`,
`missed_grace_window`, `empty_group`, `no_candidate`, `run_failed`, `batch_cancelled`,
`operator_cancelled`, `schedule_paused`, `schedule_deleted`, `repository_error`.

Reasons are stored as a stable `reason_code` plus a human-readable `reason` string.

## Entity Relationship Diagram

```mermaid
erDiagram
    repository_groups ||--o{ repository_group_members : "has"
    repository_connections ||--o{ repository_group_members : "member"
    repository_groups ||--o{ schedules : "scopes"
    repository_connections ||--o{ schedules : "scopes"
    schedules ||--o{ scheduled_batches : "produces"
    scheduled_batches ||--o{ batch_items : "contains"
    repository_connections ||--o{ batch_items : "targets"
    runs ||--o| batch_items : "backs"
    schedules ||--o{ automation_audit_events : "records"
    scheduled_batches ||--o{ automation_audit_events : "records"
    batch_items ||--o{ automation_audit_events : "records"
```

## Tables

### repository_groups

An explicit, named set of registered repositories.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `name` | TEXT | Not null, unique |
| `description` | TEXT | Nullable |
| `is_active` | INTEGER | Not null, default 1, `CHECK (is_active IN (0,1))` |
| `created_by` | TEXT | Not null |
| `created_at` | TEXT | Not null, ISO 8601 UTC |
| `updated_at` | TEXT | Not null, ISO 8601 UTC |

Indexes:

- `UNIQUE (name)`.
- `CREATE INDEX ix_groups_active ON repository_groups(is_active);`

### repository_group_members

Membership of a registered repository in a group.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `group_id` | TEXT | Not null, FK `repository_groups(id)` ON DELETE CASCADE |
| `repository_id` | TEXT | Not null, FK `repository_connections(id)` |
| `created_at` | TEXT | Not null, ISO 8601 UTC |

Indexes and constraints:

- `UNIQUE (group_id, repository_id)`.
- `CREATE INDEX ix_group_members_repository ON repository_group_members(repository_id);`

### schedules

A recurring maintenance definition. A schedule targets exactly one repository or one group.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `name` | TEXT | Not null, unique |
| `recurrence_type` | TEXT | Not null; enum `RecurrenceType` |
| `interval_minutes` | INTEGER | Nullable; required for custom, `CHECK (interval_minutes >= 60)` |
| `time_of_day` | TEXT | Nullable; `HH:MM` local time; required for daily/weekly |
| `weekday` | INTEGER | Nullable; 0–6; required for weekly |
| `timezone` | TEXT | Not null; IANA timezone name |
| `scope_type` | TEXT | Not null; enum `ScopeType` |
| `repository_id` | TEXT | Nullable; FK `repository_connections(id)` |
| `group_id` | TEXT | Nullable; FK `repository_groups(id)` |
| `goal` | TEXT | Not null, default `auto` |
| `state` | TEXT | Not null, default `paused`; enum `ScheduleState` |
| `next_run_at` | TEXT | Nullable; ISO 8601 UTC; required when enabled |
| `last_run_at` | TEXT | Nullable; ISO 8601 UTC |
| `created_by` | TEXT | Not null |
| `created_at` | TEXT | Not null, ISO 8601 UTC |
| `updated_at` | TEXT | Not null, ISO 8601 UTC |
| `deleted_at` | TEXT | Nullable, ISO 8601 UTC |

Constraints and indexes:

- `UNIQUE (name)`.
- Scope check:
  `CHECK ((scope_type = 'repository' AND repository_id IS NOT NULL AND group_id IS NULL) OR (scope_type = 'group' AND group_id IS NOT NULL AND repository_id IS NULL))`.
- Recurrence checks:
  - custom: `recurrence_type <> 'custom' OR (interval_minutes IS NOT NULL AND interval_minutes >= 60)`.
  - daily/weekly: `recurrence_type = 'custom' OR (time_of_day IS NOT NULL AND time_of_day GLOB '[0-2][0-9]:[0-5][0-9]')`.
  - weekly: `recurrence_type <> 'weekly' OR (weekday IS NOT NULL AND weekday BETWEEN 0 AND 6)`.
- State check: `CHECK (state IN ('paused','enabled','deleted'))`.
- Enabled next-run check: `CHECK (state <> 'enabled' OR next_run_at IS NOT NULL)`.
- `CREATE INDEX ix_schedules_due ON schedules(state, next_run_at);`
- `CREATE INDEX ix_schedules_group ON schedules(group_id);`
- `CREATE INDEX ix_schedules_repository ON schedules(repository_id);`

### scheduled_batches

One occurrence of a schedule, or one operator-triggered manual batch.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `schedule_id` | TEXT | Not null, FK `schedules(id)` |
| `occurrence_at` | TEXT | Nullable; ISO 8601 UTC; null for manual batches |
| `trigger` | TEXT | Not null; enum `BatchTrigger` |
| `status` | TEXT | Not null; enum `BatchStatus` |
| `reason_code` | TEXT | Nullable |
| `reason` | TEXT | Nullable |
| `started_at` | TEXT | Nullable; ISO 8601 UTC |
| `finished_at` | TEXT | Nullable; ISO 8601 UTC |
| `total_items` | INTEGER | Not null, default 0, `CHECK (total_items >= 0)` |
| `queued_count` | INTEGER | Not null, default 0, `CHECK (queued_count >= 0)` |
| `running_count` | INTEGER | Not null, default 0, `CHECK (running_count >= 0)` |
| `awaiting_human_count` | INTEGER | Not null, default 0, `CHECK (awaiting_human_count >= 0)` |
| `succeeded_count` | INTEGER | Not null, default 0, `CHECK (succeeded_count >= 0)` |
| `failed_count` | INTEGER | Not null, default 0, `CHECK (failed_count >= 0)` |
| `skipped_count` | INTEGER | Not null, default 0, `CHECK (skipped_count >= 0)` |
| `cancelled_count` | INTEGER | Not null, default 0, `CHECK (cancelled_count >= 0)` |
| `deferred_count` | INTEGER | Not null, default 0, `CHECK (deferred_count >= 0)` |
| `created_at` | TEXT | Not null, ISO 8601 UTC |

Constraints and indexes:

- `CREATE UNIQUE INDEX ux_batches_schedule_occurrence ON scheduled_batches(schedule_id, occurrence_at) WHERE trigger = 'scheduled';`
- `CHECK (trigger IN ('scheduled','manual'))`.
- `CHECK (status IN ('queued','running','completed','partial','failed','cancelled','skipped'))`.
- `CHECK (trigger <> 'scheduled' OR occurrence_at IS NOT NULL)`.
- `CREATE INDEX ix_batches_schedule_created ON scheduled_batches(schedule_id, created_at);`
- `CREATE INDEX ix_batches_status_created ON scheduled_batches(status, created_at);`

### batch_items

One repository's participation in a batch.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `batch_id` | TEXT | Not null, FK `scheduled_batches(id)` ON DELETE CASCADE |
| `repository_id` | TEXT | Not null, FK `repository_connections(id)` |
| `run_id` | TEXT | Nullable, FK `runs(id)` |
| `status` | TEXT | Not null; enum `BatchItemStatus` |
| `reason_code` | TEXT | Nullable |
| `reason` | TEXT | Nullable |
| `created_at` | TEXT | Not null, ISO 8601 UTC |
| `started_at` | TEXT | Nullable, ISO 8601 UTC |
| `finished_at` | TEXT | Nullable, ISO 8601 UTC |

Constraints and indexes:

- `UNIQUE (batch_id, repository_id)`.
- `CHECK (status IN ('queued','running','awaiting_human','succeeded','failed','skipped','cancelled','deferred'))`.
- `CREATE INDEX ix_batch_items_batch_status ON batch_items(batch_id, status);`
- `CREATE INDEX ix_batch_items_repository_status ON batch_items(repository_id, status);`
- `run_id` is set when a run is created; it remains null for skipped or deferred items.

### automation_audit_events

Append-only audit trail for groups, schedules, batches, and items.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | INTEGER | Primary key, autoincrement |
| `schedule_id` | TEXT | Nullable, FK `schedules(id)` |
| `batch_id` | TEXT | Nullable, FK `scheduled_batches(id)` |
| `item_id` | TEXT | Nullable, FK `batch_items(id)` |
| `actor_type` | TEXT | Not null; `human`, `system`, or `agent` |
| `actor_id` | TEXT | Not null |
| `action` | TEXT | Not null; stable event name |
| `occurred_at` | TEXT | Not null, ISO 8601 UTC |
| `details_json` | TEXT | Not null, default `{}`; redacted |

Indexes:

- `CREATE INDEX ix_automation_audit_schedule ON automation_audit_events(schedule_id, occurred_at);`
- `CREATE INDEX ix_automation_audit_batch ON automation_audit_events(batch_id, occurred_at);`
- `CREATE INDEX ix_automation_audit_item ON automation_audit_events(item_id, occurred_at);`
- The table is append-only except retention purge.

### scheduler_leases

A single-row lease that prevents duplicate active scheduler instances.

| Column | Type | Constraints |
|--------|------|-------------|
| `lease_name` | TEXT | Primary key; fixed value `scheduler` |
| `holder` | TEXT | Not null; host/process identity |
| `acquired_at` | TEXT | Not null, ISO 8601 UTC |
| `heartbeat_at` | TEXT | Not null, ISO 8601 UTC |
| `expires_at` | TEXT | Not null, ISO 8601 UTC |

Constraints:

- `CHECK (lease_name = 'scheduler')`.
- `CHECK (expires_at > heartbeat_at)`.
- A stale lease is one whose `expires_at` is before the current time; it may be replaced inside a
  `BEGIN IMMEDIATE` transaction.

## Relationships

- One repository group has many members; each member references one registered repository.
- One group has many schedules; one repository may also be scheduled directly.
- One schedule has many scheduled batches.
- One batch has many batch items; one item per repository per batch.
- One batch item may reference one maintenance run.
- One schedule, batch, or item may have many automation audit events.

Deleting a group cascades memberships but does not delete schedules or batch history. Group
deletion is rejected while schedules reference it. Deleting a schedule is a soft delete: batches
and items remain. Repository deletion is restricted while group memberships, schedules, or batch
items reference it.

## State Transitions

### Schedule

| From | Event | To | Guard |
|------|-------|----|-------|
| `paused` | `schedule.enabled` | `enabled` | recurrence is valid and next occurrence is computed |
| `enabled` | `schedule.paused` | `paused` | no future batches are created |
| `paused` | `schedule.deleted` | `deleted` | soft delete; history retained |
| `enabled` | `schedule.deleted` | `deleted` | next occurrence cleared; history retained |

`deleted` is terminal. A deleted schedule has `next_run_at = NULL`.

### Batch

| From | Event | To | Guard |
|------|-------|----|-------|
| — | `batch.created` | `queued` | occurrence is due or manually triggered |
| — | `batch.skipped` | `skipped` | missed grace window, overlap, or empty scope |
| `queued` | `batch.started` | `running` | executor claims the batch |
| `queued` | `batch.cancelled` | `cancelled` | operator cancellation |
| `running` | `batch.completed` | `completed` | all items terminal; at least one success/awaiting and no failures/skips/deferrals |
| `running` | `batch.partial` | `partial` | mixed outcomes |
| `running` | `batch.failed` | `failed` | all items failed |
| `running` | `batch.cancelled` | `cancelled` | operator cancellation |

A batch with no eligible items completes as `skipped` with reason `empty_group` or
`no_eligible_repositories`.

### Batch Item

| From | Event | To | Guard |
|------|-------|----|-------|
| — | `item.queued` | `queued` | repository is in scope |
| `queued` | `item.started` | `running` | executor claims the item |
| `queued` | `item.skipped` | `skipped` | ineligible repository or policy reason |
| `queued` | `item.deferred` | `deferred` | concurrency or batch time budget |
| `queued` | `item.cancelled` | `cancelled` | operator cancellation |
| `running` | `item.awaiting_human` | `awaiting_human` | run created a Draft PR |
| `running` | `item.succeeded` | `succeeded` | run completed without an outstanding PR |
| `running` | `item.failed` | `failed` | run failed |
| `running` | `item.cancelled` | `cancelled` | operator cancellation, best effort |
| `deferred` | `item.queued` | `queued` | retried in a later occurrence |

## Validation Rules

- A schedule MUST target exactly one of a repository or a group.
- A custom schedule MUST have an interval of at least 60 minutes.
- A daily or weekly schedule MUST have a valid `HH:MM` local time; weekly MUST have a weekday 0–6.
- A schedule timezone MUST be a valid IANA timezone; validation is performed by the application
  and the stored value is opaque to the database.
- An enabled schedule MUST have `next_run_at`; paused and deleted schedules MUST NOT be due.
- A scheduled occurrence MUST be unique per schedule; manual batches have `occurrence_at = NULL`
  and are exempt from the unique occurrence index.
- Each repository MUST appear at most once per batch.
- Counts on a batch MUST be non-negative and MUST be consistent with item statuses.
- A batch item's `run_id` MUST be present when its status is `awaiting_human`, `succeeded`, or
  `failed`, and absent for `skipped`, `deferred`, and `cancelled-before-start`.
- Automation audit events are append-only and MUST be redacted before persistence.
- Scheduler leases MUST expire; only the lease holder may create scheduled batches.
- Soft-deleted schedules MUST NOT create new batches.
- Group edits affect future batches only; in-flight batches keep their item snapshots.
- Repository deletion is restricted while scheduling references exist.

## SQLite Configuration

The existing connection settings remain:

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
PRAGMA synchronous = NORMAL;
```

Scheduler tick transactions use `BEGIN IMMEDIATE` to serialize due-schedule selection, batch
creation, and next-occurrence advancement.

## Retention

- Scheduled batches, batch items, and automation audit events: 90 days by default, configurable.
- Schedules and repository groups: retained until deleted. Schedule deletion is soft.
- Existing run and artifact retention is unchanged.
- Purge never removes an active batch or a batch containing an active run.
- Schedule definitions are not purged with history; deleted schedules remain for audit until an
  operator removes them.

## Mapping to Specification Entities

| Specification entity | Storage |
|----------------------|---------|
| Schedule | `schedules` |
| Repository Group | `repository_groups` + `repository_group_members` |
| Scheduled Batch | `scheduled_batches` |
| Batch Item | `batch_items` |
| Maintenance Run | existing `runs` |
| Guardrail Policy | existing `guardrail_snapshots` and run policy |
| Audit Event | `automation_audit_events` for schedules/batches; existing `audit_events` for runs |
| Operator | `created_by`, `actor_id`, and audit records |
