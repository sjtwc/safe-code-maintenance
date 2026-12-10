# Safe Code Maintenance Agent

An autonomous coding agent that analyzes a repository, proposes a small maintenance change
(dependency upgrade or localized bug fix), validates it in a Docker sandbox, and opens a GitHub
Draft PR. It never merges, never enables auto-merge, and never writes to the upstream default
branch.

## Safety model

- The bot has **read** access to the upstream repository and **write** access only to its own fork.
- Changes are pushed to an `agent/<run-id>-*` branch in the fork.
- The Draft PR is opened from the fork against the upstream default branch.
- The run ends at `awaiting_human`; a human reviews and merges.
- The GitHub adapter has no merge, auto-merge, or ready-for-review operation.
- Repository code executes only inside a hardened Docker sandbox with no host credentials.

## Validation status

- **Live dependency upgrade** (2026-12-02): `packaging` 24.0 → 24.2, Draft PR opened from the bot
  fork, upstream `main` unchanged, human closed without merge, run completed `closed_unmerged`.
- **Live model-backed bug fix** (2026-12-02): `deepseek-flash` fixed a failing `pytest` check,
  the baseline failed and post-change validation passed, the Draft PR was closed by a human, and
  the run completed `closed_unmerged`.
- **Fake-model and Docker coverage**: deterministic model tests and Docker-marked end-to-end tests
  cover the remaining paths.

## Install

```bash
uv sync
docker build -t scm-agent-sandbox:dev docker/sandbox
cp .env.example .env
```

Set `GITHUB_TOKEN`, `GITHUB_BOT_LOGIN`, `LLM_MODEL`, and `LLM_API_KEY` in `.env` or the
environment. See `specs/001-autonomous-code-agent/quickstart.md` for the full configuration.

## Usage

```bash
uv run scm-agent db upgrade
uv run scm-agent config validate
uv run scm-agent repo add owner/name --check "pytest -q" --check "ruff check ."
uv run scm-agent run start --repo owner/name
uv run scm-agent run status <run-id>
uv run scm-agent run report <run-id>
uv run scm-agent sync --run <run-id>
```

## Scheduled multi-repository runs

Repository groups and schedules are managed through the CLI:

```bash
uv run scm-agent group create nightly --repo owner/a --repo owner/b
uv run scm-agent schedule create nightly-deps \
  --group nightly \
  --daily 09:00 \
  --timezone America/New_York \
  --goal deps
uv run scm-agent schedule enable nightly-deps
uv run scm-agent scheduler tick --now 2026-12-03T14:00:00Z
uv run scm-agent batch list
uv run scm-agent batch run <batch-id>
uv run scm-agent batch show <batch-id>
```

For continuous scheduling, run:

```bash
uv run scm-agent scheduler run --poll-seconds 30
```

Schedules start paused, use explicit repository groups, and preserve the existing Draft-PR-only and
human-merge guarantees. Missed occurrences, overlap, concurrency, and cancellation are recorded in
the automation audit trail. See `docs/scheduling.md` for the operating guide.

## Lockfile-aware dependency upgrades

Repositories pinned by `uv.lock` or `poetry.lock` are upgraded from the resolved graph. The agent
moves the manifest and lockfile together with the declared tooling, installs from the updated
lockfile, rejects unrelated churn and source changes, and records the dependency chain and
before/after evidence in the run report. Pipenv, conda, requirements-with-hashes, and mixed-manager
setups are reported as unsupported. See `docs/lockfile-upgrades.md` for supported setups,
configuration, failure codes, and safety policy.

## Dry-run analysis mode

Analyze a repository without creating any remote state:

```bash
uv run scm-agent run start --repo owner/name --goal deps --mode dry_run
uv run scm-agent run report <run-id>
```

Dry-run uses the same analysis, candidate selection, guardrails, secret scanning, lockfile
handling, and sandbox validation as a real run, then stops before delivery. It creates no branch,
commit, push, fork, Draft PR, review, or upstream change, and works with read-only credentials. The
report includes the proposed diff, risk, validation, guardrails, duration, and a clearly labelled
Draft PR preview. Dry-run is also available for schedules and multi-repository batches. See
`docs/dry-run.md` for outcomes, cleanup, and failure codes.

## Onboarding diagnostics

Check whether a repository is ready before registering or scheduling it:

```bash
uv run scm-agent repo doctor owner/name
uv run scm-agent repo doctor owner/name --goal deps --json
uv run scm-agent repo doctor --group nightly
```

Diagnostics are read-only: they create no registration, fork, branch, commit, push, PR, or
configuration change, and they do not run repository code or the model. The report returns `ready`,
`ready_with_warnings`, `blocked`, or `unavailable` with stable check IDs, reasons, and remediation.
See `docs/diagnostics.md` for the check catalog and fleet behavior.

## Development

```bash
uv run ruff check .
uv run mypy src
uv run pytest
uv run pytest -m docker
```

The default suite uses fake GitHub, model, and sandbox adapters. Docker-marked tests exercise the
real sandbox. Coverage must remain at or above 80%.

## Documentation

- `specs/001-autonomous-code-agent/spec.md` — product requirements
- `specs/001-autonomous-code-agent/plan.md` — architecture and constitution check
- `specs/001-autonomous-code-agent/data-model.md` — schema and state transitions
- `specs/001-autonomous-code-agent/contracts/` — CLI, GitHub, sandbox, and run-state contracts
- `specs/001-autonomous-code-agent/quickstart.md` — end-to-end validation guide
- `docs/runbook.md` — operations and incident response
