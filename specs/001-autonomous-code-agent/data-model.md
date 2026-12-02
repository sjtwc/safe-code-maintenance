# Data Model: Autonomous Code Maintenance Agent

**Feature**: `001-autonomous-code-agent`
**Date**: 2026-12-02

## Overview

The domain store is SQLite 3.35+ accessed through SQLAlchemy 2.0 and migrated with Alembic. It
holds repository connections, maintenance runs, candidates, change sets, Draft PRs, validation
results, human decisions, audit events, guardrail snapshots, and artifact references. Large check
logs and diffs live on the filesystem and are referenced by relative path.

The database is the source of truth for run state. LangGraph nodes read and write through domain
services; the graph itself is not persisted by a LangGraph checkpointer.

## Enumerations

### RunStatus

`queued`, `analyzing`, `change_prepared`, `validating`, `draft_pr_created`, `awaiting_human`,
`completed`, `failed`, `abandoned`.

Terminal statuses: `completed`, `failed`, `abandoned`.

### RunOutcome

`merged`, `closed_unmerged`, or `NULL` while the run is not completed.

### CandidateKind

`dependency_upgrade`, `bug_fix`.

### RiskLevel

`low`, `medium`, `high`.

### ValidationPhase

`baseline`, `post_change`.

### ValidationStatus

`passed`, `failed`, `errored`, `skipped`.

### ActorType

`agent`, `human`, `system`.

### DecisionAction

`approved`, `changes_requested`, `closed`, `merged`, `commented`.

### PullRequestState

`draft`, `open`, `merged`, `closed`.

### GuardrailStatus

`passed`, `blocked`, `error`.

### ArtifactKind

`check_log`, `sandbox_log`, `diff`, `report`.

## Entity Relationship Diagram

```mermaid
erDiagram
    repository_connections ||--o{ runs : "has"
    runs ||--o{ candidates : "considers"
    runs ||--|| change_sets : "produces"
    runs ||--o| pull_requests : "creates"
    runs ||--o{ validation_results : "validates"
    runs ||--o{ human_decisions : "receives"
    runs ||--o{ audit_events : "records"
    runs ||--|| guardrail_snapshots : "applies"
    runs ||--o{ artifacts : "stores"
```

## Tables

### repository_connections

A repository the operator has authorized for analysis.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `provider` | TEXT | Not null, `CHECK (provider = 'github')` |
| `owner` | TEXT | Not null |
| `name` | TEXT | Not null |
| `default_branch` | TEXT | Not null |
| `bot_fork_owner` | TEXT | Not null; account that owns the fork |
| `check_commands_json` | TEXT | Not null, default `'[]'`; ordered list of commands |
| `is_active` | INTEGER | Not null, default 1, `CHECK (is_active IN (0,1))` |
| `created_at` | TEXT | Not null, ISO 8601 UTC |
| `updated_at` | TEXT | Not null, ISO 8601 UTC |

Constraints and indexes:

- `UNIQUE (provider, owner, name)`.
- Tokens are never stored. `bot_fork_owner` identifies the account; credentials come from the
  environment.

### runs

One maintenance run against one repository.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `repository_id` | TEXT | Not null, FK `repository_connections(id)` |
| `status` | TEXT | Not null; enum `RunStatus` |
| `outcome` | TEXT | Nullable; enum `RunOutcome` |
| `trigger` | TEXT | Not null, default `'manual'` |
| `requested_by` | TEXT | Not null; operator identity |
| `base_branch` | TEXT | Not null |
| `base_sha` | TEXT | Nullable; 40-character hex when present |
| `branch_name` | TEXT | Nullable; must start with `agent/` when present |
| `selected_candidate_id` | TEXT | Nullable; service-enforced reference to `candidates(id)` |
| `graph_version` | TEXT | Not null; orchestration version for audit |
| `attempt` | INTEGER | Not null, default 0; repair attempts used |
| `error_code` | TEXT | Nullable |
| `error_message` | TEXT | Nullable; redacted |
| `created_at` | TEXT | Not null, ISO 8601 UTC |
| `started_at` | TEXT | Nullable, ISO 8601 UTC |
| `finished_at` | TEXT | Nullable, ISO 8601 UTC |
| `updated_at` | TEXT | Not null, ISO 8601 UTC |

Constraints and indexes:

- `CHECK (status IN (...))` and `CHECK (outcome IN ('merged','closed_unmerged') OR outcome IS NULL)`.
- `CHECK (outcome IS NULL OR status = 'completed')`.
- `CHECK (attempt >= 0)`.
- `CREATE UNIQUE INDEX ux_runs_active_repo ON runs(repository_id) WHERE status NOT IN ('completed','failed','abandoned');`
  This enforces one active run per repository.
- `CREATE INDEX ix_runs_status_created ON runs(status, created_at);`
- `CREATE INDEX ix_runs_repository_created ON runs(repository_id, created_at);`

### candidates

Possible maintenance changes considered during a run.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `run_id` | TEXT | Not null, FK `runs(id)` ON DELETE CASCADE |
| `kind` | TEXT | Not null; enum `CandidateKind` |
| `target` | TEXT | Not null; package name or failure identifier |
| `summary` | TEXT | Not null |
| `rationale` | TEXT | Not null |
| `confidence` | REAL | Not null, `CHECK (confidence >= 0 AND confidence <= 1)` |
| `risk` | TEXT | Not null; enum `RiskLevel` |
| `evidence_json` | TEXT | Not null, default `'{}'` |
| `selected` | INTEGER | Not null, default 0, `CHECK (selected IN (0,1))` |
| `rejection_reason` | TEXT | Nullable |
| `created_at` | TEXT | Not null, ISO 8601 UTC |

Constraints and indexes:

- `CREATE UNIQUE INDEX ux_candidates_selected ON candidates(run_id) WHERE selected = 1;`
  This allows at most one selected candidate per run.
- `CREATE INDEX ix_candidates_run ON candidates(run_id);`
- At least one candidate must exist for a run that reaches `change_prepared`.

### change_sets

The concrete edits prepared for the selected candidate.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `run_id` | TEXT | Not null, unique, FK `runs(id)` ON DELETE CASCADE |
| `branch_name` | TEXT | Not null |
| `base_sha` | TEXT | Not null; 40-character hex |
| `head_sha` | TEXT | Not null; 40-character hex |
| `files_changed` | INTEGER | Not null, `CHECK (files_changed >= 0)` |
| `lines_added` | INTEGER | Not null, `CHECK (lines_added >= 0)` |
| `lines_removed` | INTEGER | Not null, `CHECK (lines_removed >= 0)` |
| `diff_summary` | TEXT | Not null |
| `scope_ok` | INTEGER | Not null, `CHECK (scope_ok IN (0,1))` |
| `created_at` | TEXT | Not null, ISO 8601 UTC |

Constraints and indexes:

- `UNIQUE (run_id)`.
- `CHECK (branch_name LIKE 'agent/%')`.
- `CREATE INDEX ix_change_sets_run ON change_sets(run_id);`

### pull_requests

The Draft PR delivered to the upstream repository. The PR lives in the upstream repository and is
created from the bot's fork.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `run_id` | TEXT | Not null, unique, FK `runs(id)` ON DELETE CASCADE |
| `repository_id` | TEXT | Not null, FK `repository_connections(id)` |
| `number` | INTEGER | Not null |
| `url` | TEXT | Not null |
| `head_ref` | TEXT | Not null; `bot:agent/<run-id>-<slug>` |
| `base_ref` | TEXT | Not null |
| `state` | TEXT | Not null; enum `PullRequestState` |
| `is_draft` | INTEGER | Not null, `CHECK (is_draft IN (0,1))` |
| `created_at` | TEXT | Not null, ISO 8601 UTC |
| `updated_at` | TEXT | Not null, ISO 8601 UTC |
| `merged_at` | TEXT | Nullable, ISO 8601 UTC |
| `closed_at` | TEXT | Nullable, ISO 8601 UTC |

Constraints and indexes:

- `UNIQUE (run_id)`.
- `UNIQUE (repository_id, number)`.
- `CHECK (state IN ('draft','open','merged','closed'))`.
- `CHECK (state <> 'merged' OR merged_at IS NOT NULL)`.
- `CREATE INDEX ix_pull_requests_run ON pull_requests(run_id);`

### validation_results

Baseline and post-change check results.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `run_id` | TEXT | Not null, FK `runs(id)` ON DELETE CASCADE |
| `phase` | TEXT | Not null; enum `ValidationPhase` |
| `attempt` | INTEGER | Not null, default 0, `CHECK (attempt >= 0)` |
| `status` | TEXT | Not null; enum `ValidationStatus` |
| `checks_json` | TEXT | Not null, default `'[]'`; command, exit code, duration |
| `started_at` | TEXT | Not null, ISO 8601 UTC |
| `finished_at` | TEXT | Nullable, ISO 8601 UTC |
| `log_ref` | TEXT | Nullable; relative artifact path |

Constraints and indexes:

- `UNIQUE (run_id, phase, attempt)`.
- `CREATE INDEX ix_validations_run_phase ON validation_results(run_id, phase, attempt);`

### human_decisions

Recorded reviewer actions. The agent records decisions but never acts on a merge decision.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `run_id` | TEXT | Not null, FK `runs(id)` ON DELETE CASCADE |
| `pr_number` | INTEGER | Not null |
| `reviewer` | TEXT | Not null |
| `action` | TEXT | Not null; enum `DecisionAction` |
| `comment` | TEXT | Nullable; redacted |
| `decided_at` | TEXT | Not null, ISO 8601 UTC |
| `recorded_at` | TEXT | Not null, ISO 8601 UTC |

Constraints and indexes:

- `UNIQUE (run_id, reviewer, action, decided_at)`.
- `CREATE INDEX ix_human_decisions_run ON human_decisions(run_id);`

### audit_events

Append-only audit trail for every run.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | INTEGER | Primary key, autoincrement |
| `run_id` | TEXT | Not null, FK `runs(id)` ON DELETE CASCADE |
| `seq` | INTEGER | Not null, `CHECK (seq > 0)` |
| `occurred_at` | TEXT | Not null, ISO 8601 UTC |
| `actor_type` | TEXT | Not null; enum `ActorType` |
| `actor_id` | TEXT | Not null |
| `action` | TEXT | Not null; stable event name |
| `details_json` | TEXT | Not null, default `'{}'`; redacted |

Constraints and indexes:

- `UNIQUE (run_id, seq)`.
- `CREATE INDEX ix_audit_events_run_time ON audit_events(run_id, occurred_at);`
- Audit events are append-only; the service layer rejects updates and deletes except retention
  purge.

### guardrail_snapshots

Immutable snapshot of the guardrail policy applied to a run.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `run_id` | TEXT | Not null, unique, FK `runs(id)` ON DELETE CASCADE |
| `policy_json` | TEXT | Not null |
| `max_files` | INTEGER | Not null, `CHECK (max_files > 0)` |
| `max_lines` | INTEGER | Not null, `CHECK (max_lines > 0)` |
| `allowed_kinds_json` | TEXT | Not null |
| `protected_paths_json` | TEXT | Not null |
| `secret_scan_status` | TEXT | Not null; enum `GuardrailStatus` |
| `created_at` | TEXT | Not null, ISO 8601 UTC |

Constraints and indexes:

- `UNIQUE (run_id)`.
- The table is insert-only; the service layer rejects updates.

### artifacts

References to filesystem artifacts.

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | TEXT | Primary key, UUID |
| `run_id` | TEXT | Not null, FK `runs(id)` ON DELETE CASCADE |
| `kind` | TEXT | Not null; enum `ArtifactKind` |
| `relative_path` | TEXT | Not null; relative to the artifact root |
| `sha256` | TEXT | Not null; 64-character hex |
| `size_bytes` | INTEGER | Not null, `CHECK (size_bytes >= 0)` |
| `created_at` | TEXT | Not null, ISO 8601 UTC |

Constraints and indexes:

- `UNIQUE (run_id, relative_path)`.
- `CREATE INDEX ix_artifacts_run ON artifacts(run_id);`
- Paths MUST be relative and MUST NOT contain `..`; the artifact store resolves and validates
  paths before reading or writing.

### schema_migrations

Managed by Alembic. Not part of the domain model.

## Relationships

- One repository connection has many runs.
- One run has many candidates; at most one is selected.
- One run has exactly one change set when it reaches `change_prepared`.
- One run has at most one Draft PR.
- One run has many validation results (baseline per attempt and post-change per attempt).
- One run has many human decisions.
- One run has many audit events.
- One run has exactly one guardrail snapshot.
- One run has many artifacts.

Deleting a run cascades to its children. Deleting a repository connection is restricted while runs
reference it.

## State Transitions

| From | Event | To | Guard |
|------|-------|----|-------|
| `queued` | `run.started` | `analyzing` | repository access verified |
| `analyzing` | `candidate.selected` | `change_prepared` | exactly one candidate selected |
| `analyzing` | `no_candidate` | `abandoned` | no eligible candidate |
| `analyzing` | `analysis.failed` | `failed` | typed unrecoverable error |
| `change_prepared` | `validation.started` | `validating` | workspace and change set ready |
| `validating` | `validation.passed` | `draft_pr_created` | post-change checks pass and guardrails pass |
| `validating` | `validation.retry` | `change_prepared` | `attempt < max_repair_attempts` |
| `validating` | `validation.failed` | `failed` | attempts exhausted or non-retryable failure |
| `draft_pr_created` | `pr.created` | `awaiting_human` | Draft PR exists |
| `draft_pr_created` | `pr.failed` | `failed` | PR creation failed after retries |
| `awaiting_human` | `human.merged` | `completed` | PR merged; outcome `merged` |
| `awaiting_human` | `human.closed` | `completed` | PR closed without merge; outcome `closed_unmerged` |
| any non-terminal | `run.cancelled` | `abandoned` | human cancellation or policy rejection |
| any non-terminal | `system.error` | `failed` | unrecoverable error |

`completed`, `failed`, and `abandoned` are terminal. No transition leaves a terminal state.

## Validation Rules

- Run status changes MUST go through the domain state machine service. The database `CHECK`
  constraints are a second line of defense, not the primary enforcement.
- One active run per repository is enforced by `ux_runs_active_repo`.
- At most one selected candidate per run is enforced by `ux_candidates_selected`.
- A run MUST NOT have more than one change set or one pull request.
- `base_sha` and `head_sha` MUST be 40-character hexadecimal strings when present.
- `branch_name` MUST start with `agent/`.
- `confidence` MUST be between 0 and 1 inclusive.
- `files_changed`, `lines_added`, `lines_removed`, `size_bytes`, and `attempt` MUST be non-negative.
- `outcome` MUST be `NULL` unless `status = 'completed'`.
- `merged_at` MUST be set when `pull_requests.state = 'merged'`.
- Audit event `seq` MUST increase monotonically per run; the unique index enforces no duplicates.
- `error_message`, `comment`, and `details_json` MUST be redacted before persistence.
- Repository credentials MUST NOT be stored in any table.
- Guardrail snapshots and audit events are append-only; only retention purge may delete them.
- Artifact paths MUST be relative, normalized, and free of `..` traversal.

## SQLite Configuration

Every connection applies:

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
PRAGMA synchronous = NORMAL;
```

Write transactions that change run state use `BEGIN IMMEDIATE` to avoid upgrade deadlocks.

## Retention

- Runs, candidates, change sets, validation results, human decisions, audit events, and guardrail
  snapshots: 90 days by default.
- Artifacts: 30 days by default.
- Retention values are configurable. A `scm-agent admin purge` command removes expired rows and
  artifact files; operators SHOULD export audit data before purging when required.
- The agent never purges an active run, a run awaiting a human decision, or an open Draft PR.

## Mapping to Specification Entities

| Specification entity | Storage |
|----------------------|---------|
| Repository Connection | `repository_connections` |
| Maintenance Run | `runs` + `audit_events` |
| Candidate Change | `candidates` |
| Proposed Change Set | `change_sets` |
| Validation Result | `validation_results` + artifacts |
| Draft PR | `pull_requests` |
| Human Decision | `human_decisions` |
| Audit Event | `audit_events` |
| Guardrail Policy | `guardrail_snapshots` |
