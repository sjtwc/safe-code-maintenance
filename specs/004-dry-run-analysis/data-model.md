# Data Model: Dry-Run Analysis Mode

**Feature**: `004-dry-run-analysis`
**Date**: 2026-12-05

## Overview

Dry-run reuses the existing run, candidate, change-set, validation, guardrail, audit, and artifact
tables. New fields identify the run mode and analysis outcome; a dedicated `dry_run_reports` table
retains the delivery preview and redacted report. Schedules and scheduled batches gain a mode plus
dry-run summary counters. No parallel analysis tables are introduced.

## Enumerations

### RunMode

`real`, `dry_run`.

### DryRunOutcome

`analysis_completed`, `no_candidate`, `validation_failed`, `guardrail_blocked`,
`unsupported_repository`, `execution_error`, `interrupted`.

### Existing enums reused

`RunStatus`, `CandidateKind`, `RiskLevel`, `ValidationPhase`, `ValidationStatus`,
`GuardrailStatus`, `BatchStatus`, `BatchItemStatus`, `BatchTrigger`, `ScheduleState`.

## Entity Relationship Diagram

```mermaid
erDiagram
    runs ||--o| dry_run_reports : "produces"
    runs ||--o{ candidates : "considers"
    runs ||--o| change_sets : "previews"
    runs ||--o{ validation_results : "validates"
    runs ||--o| guardrail_snapshots : "bounds"
    runs ||--o{ audit_events : "records"
    runs ||--o{ artifacts : "stores"
    schedules ||--o{ scheduled_batches : "creates"
    scheduled_batches ||--o{ batch_items : "contains"
    batch_items ||--o| runs : "executes"
```

## Tables

### runs extension

| Column | Type | Constraints |
|--------|------|-------------|
| `mode` | TEXT | Not null, default `'real'`, `CHECK (mode IN ('real','dry_run'))` |
| `analysis_outcome` | TEXT | Nullable; `CHECK (analysis_outcome IS NULL OR analysis_outcome IN ('analysis_completed','no_candidate','validation_failed','guardrail_blocked','unsupported_repository','execution_error','interrupted'))` |

Rules:

- `mode` is immutable after creation.
- Real runs keep `analysis_outcome IS NULL`.
- A dry-run with `status = 'completed'` MUST have a non-null `analysis_outcome`.
- Existing `outcome` remains for human-merge tracking and stays null for dry-runs.
- The existing one-active-run-per-repository index applies to both modes.

### dry_run_reports

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `run_id` | TEXT | Not null, unique, FK `runs(id)` ON DELETE CASCADE |
| `outcome` | TEXT | Not null; enum `DryRunOutcome` |
| `duration_seconds` | INTEGER | Not null, `CHECK (duration_seconds >= 0)` |
| `delivery_preview_json` | TEXT | Not null; title, body, proposed branch, base branch |
| `report_json` | TEXT | Not null; redacted analysis report summary |
| `created_at` | TEXT | Not null, ISO 8601 UTC |

Indexes and constraints:

- `UNIQUE (run_id)` — one dry-run report per run.
- `CHECK (outcome IN (...))` for the full `DryRunOutcome` set.
- `CREATE INDEX ix_dry_run_reports_created ON dry_run_reports(created_at);`
- Only runs with `mode = 'dry_run'` may own a report; enforced in the service layer because SQLite
  cannot express a cross-table CHECK.

### schedules extension

| Column | Type | Constraints |
|--------|------|-------------|
| `mode` | TEXT | Not null, default `'real'`, `CHECK (mode IN ('real','dry_run'))` |

### scheduled_batches extension

| Column | Type | Constraints |
|--------|------|-------------|
| `mode` | TEXT | Not null, default `'real'`, `CHECK (mode IN ('real','dry_run'))` |
| `analyzed_count` | INTEGER | Not null, default 0, `CHECK (analyzed_count >= 0)` |
| `no_candidate_count` | INTEGER | Not null, default 0, `CHECK (no_candidate_count >= 0)` |
| `guardrail_blocked_count` | INTEGER | Not null, default 0, `CHECK (guardrail_blocked_count >= 0)` |

Existing counters (`succeeded_count`, `failed_count`, `skipped_count`, `deferred_count`,
`cancelled_count`, `awaiting_human_count`) remain and are populated for both modes.

### Existing tables reused

- `candidates` stores every considered candidate and the selected one, exactly as a real run.
- `change_sets` stores the proposed branch name, base/head SHAs, file/line counts, and diff summary.
  For dry-runs `head_sha` is the base SHA because no commit is created.
- `validation_results` stores baseline and post-change results.
- `guardrail_snapshots` stores scope, protected-path, secret-scan, and lockfile limits.
- `audit_events` stores mode, stage progress, outcome, and the no-remote-side-effects confirmation.
- `artifacts` stores the redacted `dry-run-report.md`, proposed diff, and validation logs.
- `pull_requests` has no row for a dry-run.

## Relationships

- One run has at most one dry-run report (only when `mode = dry_run`).
- A dry-run report references the run and is deleted with it.
- A scheduled batch has many batch items; each item references at most one run.
- A schedule has many batches; each batch inherits the schedule mode at creation.
- Reports and artifacts are retained under the existing retention policy.

## Dry-Run Lifecycle

| Stage | Event | Result |
|-------|-------|--------|
| Creation | `run.created` | `mode` recorded, `analysis_outcome` null |
| Access | `access.verified` | read access confirmed; no fork or sync |
| Workspace | `workspace.prepared` | temporary clone; no branch or remote |
| Baseline | `baseline.passed` / `baseline.failed` | validation row stored |
| Selection | `candidate.selected` / `no_candidate` | candidates persisted |
| Application | `change.applied` | working-tree diff and change set; no commit |
| Guardrails | `guardrail.passed` / `guardrail.blocked` | same limits and secret scan |
| Validation | `validation.passed` / `validation.failed` | post-change results stored |
| Report | `dry_run.previewed` | preview and report persisted |
| Completion | `dry_run.completed` | status `completed`, outcome set, no PR |
| Failure | `run.failed` | status `failed`, outcome `execution_error`, report retained |
| Interruption | `dry_run.interrupted` | outcome `interrupted`, workspace cleaned |

Blocked outcomes (`no_candidate`, `guardrail_blocked`, `validation_failed`,
`unsupported_repository`, `execution_error`, `interrupted`) still produce a report and never a
Draft PR.

## Validation Rules

- `mode` MUST be `real` or `dry_run`.
- A dry-run MUST NOT create a `pull_requests` row.
- A dry-run MUST NOT write to `pull_requests`, remote branches, forks, reviews, or the upstream
  default branch.
- A completed dry-run MUST have a `dry_run_reports` row and a non-null `analysis_outcome`.
- `delivery_preview_json` MUST contain the proposed title, body, branch name, and base branch, and
  MUST NOT contain a live PR URL.
- `report_json`, the diff artifact, and validation logs MUST be redacted before persistence.
- Batch `analyzed_count + no_candidate_count + guardrail_blocked_count + failed_count +
  skipped_count` MUST NOT exceed `total_items`; deferred and cancelled items are counted
  separately.
- A schedule's mode is copied to each batch at creation; changing the schedule does not rewrite
  historical batches.
- One active run per repository still applies; no dry-run-specific concurrency exception is added.

## Retention

- `dry_run_reports` follows the existing 90-day run retention and cascades on run purge.
- `dry-run-report.md`, proposed diff, and validation logs follow the existing artifact retention.
- Audit events follow the existing run retention.
- No raw secrets or private URLs are retained at any point.

## Mapping to Specification Entities

| Specification entity | Storage |
|----------------------|---------|
| Dry-Run Request | `runs` row with `mode = 'dry_run'`, `trigger`, `requested_by`, timestamps |
| Analysis Report | `dry_run_reports.report_json` plus run/candidate/validation/guardrail records |
| Proposed Diff | `change_sets.diff_summary` and the redacted diff artifact |
| Validation Result | existing `validation_results` and artifacts |
| Guardrail Result | existing `guardrail_snapshots` and audit events |
| Delivery Preview | `dry_run_reports.delivery_preview_json` |
| Dry-Run Batch | `scheduled_batches.mode` and dry-run counters plus `batch_items` |
| Audit Event | existing `audit_events` with dry-run actions and no-side-effect details |
