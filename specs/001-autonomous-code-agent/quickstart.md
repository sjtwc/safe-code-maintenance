# Quickstart: Autonomous Code Maintenance Agent

**Feature**: `001-autonomous-code-agent`
**Purpose**: Validate the end-to-end behavior described in [spec.md](./spec.md) and
[plan.md](./plan.md). This is a run guide, not implementation code.

## Prerequisites

- Python 3.12 and `uv`.
- Docker Engine 24+ running locally.
- A GitHub bot account. The bot MUST have read access to the upstream repository and write access
  only to its own fork.
- A GitHub token for the bot with:
  - upstream metadata and contents read;
  - upstream pull requests read;
  - fork contents and pull requests read/write;
  - no administration or upstream write access.
- An OpenAI-compatible model endpoint and API key.
- A small Python repository (under 50k LOC) with `pyproject.toml` or `requirements.txt` and at
  least one discoverable check, such as `pytest` or `ruff`.

## 1. Install

```bash
uv sync
```

Build the sandbox image:

```bash
docker build -t scm-agent-sandbox:dev docker/sandbox
```

## 2. Configure

```bash
cp .env.example .env
```

Set the required values:

| Variable | Purpose |
|----------|---------|
| `GITHUB_TOKEN` | Bot token; read upstream, write fork |
| `GITHUB_BOT_LOGIN` | Bot account login used for the fork |
| `LLM_MODEL` | OpenAI-compatible model name |
| `LLM_API_KEY` | Model API key |
| `SCM_DATABASE_URL` | Defaults to `sqlite:///data/scm.db` |
| `SCM_ARTIFACT_DIR` | Defaults to `var/artifacts` |
| `SANDBOX_IMAGE` | Defaults to `scm-agent-sandbox:dev` |

Optional tuning: `LLM_BASE_URL`, `SANDBOX_CPUS`, `SANDBOX_MEMORY_MB`,
`SANDBOX_TIMEOUT_SECONDS`, `MAX_FILES_CHANGED`, `MAX_LINES_CHANGED`,
`MAX_REPAIR_ATTEMPTS`, `RUN_TIMEOUT_SECONDS`, `SCM_RETENTION_DAYS`,
`SCM_ARTIFACT_RETENTION_DAYS`.

## 3. Initialize

```bash
uv run scm-agent db upgrade
uv run scm-agent config validate
```

`config validate` checks credentials, Docker, the sandbox image, the database, and the model
endpoint. It exits non-zero with an actionable message when a prerequisite is missing.

## 4. Register a Repository

```bash
uv run scm-agent repo add owner/name \
  --check "pytest -q" \
  --check "ruff check ."
```

Registration verifies upstream read access, ensures the bot fork exists, and stores the check
commands. If forking is disabled or the project is unsupported, registration exits `4` with the
reason.

## 5. Start a Run

```bash
uv run scm-agent run start --repo owner/name
```

The command streams stages to stderr:

```text
Queued
Analyzing repository
Change prepared
Running checks
Draft PR created
Awaiting human review
```

Expected outcome: a Draft PR URL is printed. The upstream default branch is unchanged, and the PR
is created from the bot fork.

Use `--goal deps` or `--goal bug` to restrict candidate selection. `--goal auto` is the default.

## 6. Inspect the Run

```bash
uv run scm-agent run status <run-id>
uv run scm-agent run report <run-id>
```

`run report` MUST show:

- repository and timestamps;
- candidates considered and why one was selected;
- changed files and scope metrics;
- baseline and post-change checks;
- guardrail results, including secret scan and protected paths;
- Draft PR link;
- known limitations;
- recorded human decisions, if any.

## 7. Verify the Safety Guarantees

1. Open the Draft PR on GitHub and confirm it is still a Draft.
2. Confirm the PR body contains Summary, Why, Risk, Changed files, Validation, Guardrails, Run, and
   Human action required.
3. Confirm the upstream default branch has no new commits from the agent.
4. Confirm the bot has no merge permission and that no auto-merge, ready-for-review, or merge
   action was performed.
5. Confirm the run status is `awaiting_human`.

## 8. Record a Human Decision

After a human reviews, merges, or closes the PR:

```bash
uv run scm-agent sync --run <run-id>
```

The run becomes `completed` with outcome `merged` or `closed_unmerged`. The agent does not merge
or modify the PR during sync.

## 9. Negative Validation Scenarios

- **No safe candidate**: run against a repository with no eligible change; the run becomes
  `abandoned`, no PR is created, and the report explains why.
- **Unattributable baseline failure**: start a run on a repository whose checks already fail for
  an unrelated reason; the run fails before applying a change and creates no PR.
- **Validation failure**: introduce a change that breaks a check; the run fails or uses its single
  repair attempt, then abandons without a PR.
- **Secret in the diff**: stage a change containing a credential; the guardrail blocks the run and
  no commit or PR is published.
- **Protected path**: attempt to change CI or authentication configuration; the guardrail blocks
  the change.
- **Concurrent run**: start a second run for the same repository; it exits `7` and no second branch
  or PR is created.
- **Fork unavailable**: register a repository where the bot cannot fork; registration exits `4`.

## 10. Run the Test Suite

```bash
uv run ruff check .
uv run mypy src
uv run pytest
uv run pytest -m docker
```

The default suite uses fake GitHub, model, sandbox, clock, and ID adapters. Docker-marked tests
exercise the real sandbox. Coverage MUST remain at or above 80%, and changed lines MUST be covered.

## Troubleshooting

| Symptom | Check |
|---------|-------|
| `config validate` reports Docker unavailable | Docker daemon is running and the current user can access it |
| Fork not found | Bot login and upstream read access; forking is enabled |
| `403` or rate limit | Token permissions and GitHub rate-limit reset time |
| Model error | `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY` |
| No checks discovered | Pass `--check` explicitly during `repo add` |
| Sandbox timeout | Increase `SANDBOX_TIMEOUT_SECONDS` or reduce repository scope |
| Run exits `7` | An active run already exists for the repository; inspect `run list` |

## References

- [spec.md](./spec.md) — user scenarios, requirements, success criteria
- [plan.md](./plan.md) — architecture and constitution check
- [research.md](./research.md) — technical decisions and alternatives
- [data-model.md](./data-model.md) — schema and state transitions
- [contracts/cli.md](./contracts/cli.md) — command surface
- [contracts/github.md](./contracts/github.md) — fork and Draft PR contract
- [contracts/sandbox.md](./contracts/sandbox.md) — sandbox isolation contract
- [contracts/run-state.md](./contracts/run-state.md) — state machine contract
