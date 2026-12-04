# Quickstart: Dry-Run Analysis Mode

**Feature**: `004-dry-run-analysis`
**Purpose**: Validate manual, report, parity, batch, and scheduled dry-run behavior without creating
any remote state.

## Prerequisites

- The existing agent is installed and configured (`uv sync`, sandbox image built, `.env` set).
- Docker is running.
- A fixture repository is registered with at least one check command.
- The GitHub token may be read-only; write-capable tokens must still produce no writes.
- Use local fixture repositories and fake GitHub/model/sandbox adapters for deterministic
  validation. Live GitHub validation is optional.

## 1. Manual Dry-Run on a Lockfile Repository

```bash
uv run scm-agent repo add owner/uv-fixture --check "pytest -q"
uv run scm-agent run start --repo owner/uv-fixture --goal deps --mode dry_run
uv run scm-agent run report <run-id>
```

Expected:

- the run ends `completed` with `analysis_outcome = analysis_completed`;
- the report includes candidates, selected candidate, proposed diff, changed files, risk,
  validation, guardrails, duration, and a delivery preview;
- the report is labelled `Dry-Run Analysis` and has no live PR URL;
- no local or remote branch, commit, push, fork, or Draft PR exists;
- the upstream default branch SHA is unchanged.

## 2. `--dry-run` Alias

```bash
uv run scm-agent run start --repo owner/uv-fixture --goal deps --dry-run
```

Expected: identical behavior to `--mode dry_run`.

## 3. No Candidate

Use a fixture with no outdated or vulnerable dependency.

```bash
uv run scm-agent run start --repo owner/up-to-date --goal deps --mode dry_run
uv run scm-agent run report <run-id>
```

Expected: `analysis_outcome = no_candidate`, a report explaining the reason, and no remote changes.

## 4. Validation Failure

Use a fixture whose post-change checks fail.

```bash
uv run scm-agent run start --repo owner/failing-checks --goal deps --mode dry_run
uv run scm-agent run report <run-id>
```

Expected: `analysis_outcome = validation_failed`, failed checks in the report, no PR, and no remote
changes.

## 5. Guardrail and Secret Blocking

Use a fixture that modifies a protected path or contains a secret.

```bash
uv run scm-agent run start --repo owner/guardrail-fixture --goal auto --mode dry_run
uv run scm-agent run report <run-id>
```

Expected: `analysis_outcome = guardrail_blocked`, the same guardrail result as a real run, no PR,
and no secret-bearing values in the report or artifacts.

## 6. Read-Only Credentials

Configure a token with read-only repository access and repeat scenario 1.

Expected: the dry-run succeeds without requesting write access.

## 7. Write-Capable Credentials

Configure a token with write access and repeat scenario 1.

Expected: still zero branches, commits, pushes, forks, PRs, reviews, auto-merge, or ready-for-review
actions. Inspect the audit trail for `remote_side_effects: false`.

## 8. Parity with Real Mode

Run the same fixture in both modes with deterministic fakes:

```bash
uv run pytest tests/integration/test_dry_run_parity.py -q
```

Expected:

- both modes select the same candidate;
- the proposed diff text matches;
- guardrail results match;
- validation outcomes match;
- only delivery differs (real mode has a Draft PR; dry-run has a report and no PR).

## 9. Multi-Repository Dry-Run Batch

```bash
uv run scm-agent group create eval --repo owner/a --repo owner/b --repo owner/broken
uv run scm-agent schedule create eval-deps \
  --group eval \
  --daily 09:00 \
  --timezone UTC \
  --goal deps \
  --mode dry_run
uv run scm-agent schedule enable eval-deps
uv run scm-agent scheduler tick --now 2026-12-05T09:00:00Z
uv run scm-agent batch list
uv run scm-agent batch show <batch-id>
```

Expected:

- one analysis report per repository;
- the failing repository does not block the others;
- the batch summary shows analyzed, no-candidate, guardrail-blocked, failed, skipped, and deferred
  counts;
- `draft_prs_created` is 0.

## 10. Scheduled Dry-Run Recurrence

```bash
uv run scm-agent schedule show eval-deps
```

Expected: `next_run_at` advanced normally and no real run or Draft PR was created.

## 11. Interruption and Cleanup

Cancel a dry-run while it is validating:

```bash
uv run scm-agent run cancel <run-id>
uv run scm-agent run report <run-id>
```

Expected: `analysis_outcome = interrupted`, a report is retained, the workspace directory is gone,
and no remote state changed.

## 12. Verify No Side Effects

For any completed dry-run:

1. The run has `mode = dry_run` and no `pull_requests` row.
2. No local or remote branch was created.
3. No commit exists beyond the base SHA.
4. No fork was created or synchronized.
5. The upstream default branch SHA is unchanged.
6. The workspace directory no longer exists.
7. Report artifacts and audit records are the only retained outputs.
8. The report contains no tokens, credentials, or private URLs.

## 13. Run the Test Suite

```bash
uv run pytest tests/unit/services/test_dry_run_service.py
uv run pytest tests/integration/test_dry_run_parity.py
uv run pytest tests/integration/test_dry_run_batch.py
uv run pytest tests/security/test_dry_run_redaction.py
uv run pytest -m "docker or e2e"
```

## Troubleshooting

| Symptom | Check |
|---------|-------|
| `dry_run_violation` | A delivery method was called; inspect the audit event |
| `no_candidate` | Candidate inputs and goal |
| `validation_failed` | Baseline and post-change checks |
| `guardrail_blocked` | Scope, protected paths, secret scan, lockfile limits |
| `unsupported_repository` | Repository setup, authorization, and check discovery |
| `concurrent_run` | Another active run for the repository |
| Workspace remains | Cleanup path and recovery service |
| Report contains a secret | Redaction and secret-scan tests |

## References

- [spec.md](./spec.md) — user scenarios, requirements, success criteria
- [plan.md](./plan.md) — architecture and constitution check
- [research.md](./research.md) — design decisions
- [data-model.md](./data-model.md) — mode, outcome, and report schema
- [contracts/dry-run-mode.md](./contracts/dry-run-mode.md)
- [contracts/dry-run-report.md](./contracts/dry-run-report.md)
- [contracts/dry-run-batch.md](./contracts/dry-run-batch.md)
- [contracts/no-side-effects.md](./contracts/no-side-effects.md)
