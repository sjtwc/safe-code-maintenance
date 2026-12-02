# CLI Contract

**Feature**: `001-autonomous-code-agent`
**Surface**: `scm-agent` console command

## Global Conventions

- Results are written to stdout; progress and diagnostics are written to stderr.
- Human-readable output is the default. `--json` emits a single JSON envelope to stdout and
  suppresses non-JSON text on stdout.
- `--no-color` disables ANSI color. Color MUST never be the only carrier of meaning.
- `--verbose` adds stage detail; `--debug` adds stack traces. Default errors are actionable
  messages without stack traces or internal identifiers.
- Secrets and tokens MUST never appear in output, logs, or JSON.
- Every command is safe to re-run unless it is explicitly marked as mutating.
- Exit codes are stable and documented below.

## Exit Codes

| Code | Meaning |
|------|---------|
| `0` | Success |
| `1` | Unexpected internal error |
| `2` | Invalid usage, configuration, or missing prerequisite |
| `3` | Run, repository, or artifact not found |
| `4` | Blocked by policy or guardrail |
| `5` | External service failure (GitHub, model, Docker) after retries |
| `6` | Validation failure (baseline or post-change checks) |
| `7` | Conflict or concurrent run |
| `8` | Timeout |

## JSON Envelope

Success:

```json
{
  "ok": true,
  "data": {},
  "error": null,
  "meta": {
    "command": "run.status",
    "run_id": "0f3c...",
    "version": "0.1.0"
  }
}
```

Failure:

```json
{
  "ok": false,
  "data": null,
  "error": {
    "code": "concurrent_run",
    "message": "An active run already exists for this repository.",
    "details": {"run_id": "0f3c..."}
  },
  "meta": {"command": "run.start", "version": "0.1.0"}
}
```

## Commands

### `scm-agent repo add <owner>/<name>`

Register a repository and verify access.

Options:

- `--default-branch <branch>`: override detected default branch.
- `--check <command>`: repeatable; ordered check command. If omitted, auto-detection is used.
- `--bot-fork-owner <login>`: fork owner; defaults to the authenticated bot account.

Behavior:

- Verifies upstream read access.
- Ensures the bot fork exists or reports that forking is unavailable.
- Stores the connection; never stores a token.
- Exits `4` when the repository is unsupported (forking disabled, non-Python project, no checks).

### `scm-agent repo list [--json]`

Lists registered repositories with default branch, fork owner, check count, and active-run count.

### `scm-agent repo remove <owner>/<name> [--force]`

Removes a connection. Without `--force`, refuses when runs exist.

### `scm-agent run start --repo <owner>/<name> [--goal <auto|deps|bug>]`

Starts one maintenance run. The default goal is `auto`.

Behavior:

- Verifies access and acquires the per-repository run lock.
- Runs the state machine synchronously and streams stages to stderr.
- On success, prints the run ID, final status, and Draft PR URL.
- Returns `7` if another run is active for the repository.
- Never merges, enables auto-merge, or marks a PR ready for review.

### `scm-agent run status <run-id> [--json]`

Returns the current status, stage, timestamps, selected candidate, branch, and PR link. Intended
p95 latency is under 200 ms.

### `scm-agent run list [--repo <owner>/<name>] [--status <status>] [--limit <n>] [--json]`

Lists runs, newest first. Default limit is 20.

### `scm-agent run report <run-id> [--format <markdown|json>]`

Renders the audit summary: repository, timestamps, candidates considered, selected candidate,
changed files, baseline and post-change checks, guardrails, Draft PR, known limitations, and human
decisions.

### `scm-agent run cancel <run-id>`

Requests cancellation of a non-terminal run. The run becomes `abandoned`; the sandbox is cleaned
up. An already-created Draft PR is left in place for the human to close or keep.

### `scm-agent sync [--repo <owner>/<name>] [--run <run-id>]`

Polls upstream PR state, reviews, and merge/close status; records human decisions; completes runs
whose PR is merged or closed. Does not merge or modify the PR.

### `scm-agent recover`

Finds stale active runs, marks them failed, removes orphan sandbox containers, and reports
cleanup actions. Safe to run on startup.

### `scm-agent admin purge [--dry-run]`

Applies configured retention to runs and artifacts. Never purges active runs, runs awaiting a
human decision, or open Draft PRs. `--dry-run` reports what would be removed.

### `scm-agent config validate`

Validates configuration, credentials, Docker availability, sandbox image presence, database
connectivity, and model connectivity. Exits `2` on invalid configuration and `5` on unavailable
external services.

### `scm-agent db upgrade`

Applies Alembic migrations to the configured database.

## Safety Contract

- There is no `merge`, `auto-merge`, `ready`, or `push-to-main` command.
- `run start` cannot target a repository where the bot has write access to the upstream.
- All mutating commands are explicit, produce an audit event, and redact secrets.
- `--json` output is stable enough for scripts; fields may be added but not removed without a
  versioned contract change.
