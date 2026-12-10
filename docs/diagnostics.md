# Onboarding Diagnostics

Onboarding diagnostics answer one question before registration, scheduling, or delivery: **is this
repository ready for the agent?** The assessment is read-only and does not register the repository,
run repository code, call the model, or create any remote state.

## Usage

```bash
scm-agent repo doctor owner/name
scm-agent repo doctor owner/name --goal deps
scm-agent repo doctor owner/name --check "pytest -q" --json
scm-agent repo doctor owner/name --save
scm-agent repo doctor --group nightly
```

`repo doctor` works for unregistered repositories. Use `--group` to assess an existing repository
group.

## Overall status

| Status | Meaning |
|--------|---------|
| `ready` | All checks pass |
| `ready_with_warnings` | No blocking findings, but one or more warnings |
| `blocked` | At least one blocking finding |
| `unavailable` | The repository could not be assessed |

Exit codes: `0` ready, `2` ready-with-warnings, `3` unavailable, `4` blocked.

## Check catalog

| Check | Severity | What it evaluates |
|-------|----------|-------------------|
| `access` | blocking | Read access and default branch |
| `registration` | info | Unregistered, active, or inactive |
| `active_work` | warning | Active run or open Draft PR |
| `agent_branches` | warning | Existing `agent/*` branches |
| `size` | blocking | Tracked lines against `SCM_MAX_REPOSITORY_LINES` |
| `checks` | blocking | Discoverable or configured check commands |
| `dependencies` | blocking | uv/Poetry lockfile detection and consistency |
| `protected_paths` | info | Presence of protected paths |
| `secrets` | blocking | Baseline secret scan |
| `configuration` | blocking | GitHub and model configuration for the goal |
| `readiness_caveat` | info | Preflight-only reminder |

Every warning or failure includes a reason and remediation. `next_actions` lists the ordered fixes.

## What runs

- Read-only repository access check.
- Temporary shallow clone of the default branch.
- Tracked-file inspection for size, checks, dependencies, protected paths, and secrets.
- Read-only dependency-tool consistency check where available.
- Configuration presence check.

## What never runs

- Repository tests, builds, installs, or scripts.
- The model or the Docker sandbox.
- Registration, fork, branch, commit, push, PR, review, merge, or configuration changes.
- Auto-merge or ready-for-review actions.

The workspace is removed after success, failure, timeout, or interruption.

## Report

`--json` returns a stable document with `diagnostic_id`, `mode`, `scope`, `target`, `overall_status`,
`checks[]`, `next_actions[]`, `caveat`, and `remote_side_effects: false`. `--save` retains a redacted
Markdown and JSON report under the artifact directory.

Reports never include tokens, credentials, private source URLs, or secret values.

## Fleet diagnostics

`--group` produces one independent report per repository and a summary with ready,
ready-with-warnings, blocked, and unavailable totals. A missing, inactive, or unauthorized
repository is reported as unavailable and does not stop the rest of the fleet.

## Relationship to dry-run

A diagnostic is a fast preflight. It does not select a candidate, generate a change, or run sandbox
validation. Use `run start --mode dry_run` to verify the actual change. A `ready` diagnostic is not
approval and does not authorize delivery.

## Configuration

| Setting | Default | Purpose |
|---------|---------|---------|
| `SCM_MAX_REPOSITORY_LINES` | `50000` | Supported repository size |
| `SCM_DIAGNOSTIC_TIMEOUT_SECONDS` | `120` | Per-repository diagnostic timeout |
| `SCM_DIAGNOSTIC_MAX_SCAN_FILES` | `2000` | Secret-scan file cap |
| `SCM_DIAGNOSTIC_MAX_PARALLEL` | `4` | Fleet assessment concurrency |

## Troubleshooting

| Symptom | Check |
|---------|-------|
| `unavailable` | Repository name, token access, network, rate limits |
| Blocked on `checks` | Add tests or pass `--check` |
| Blocked on `dependencies` | One supported uv/Poetry pair with a consistent lockfile |
| Blocked on `secrets` | Remove or rotate the finding |
| Warning on active work | Wait for the run/PR to finish |
| No saved report | `--save` was not requested |
