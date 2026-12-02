# GitHub Contract

**Feature**: `001-autonomous-code-agent`
**Integration**: GitHub.com REST API via the `RepositoryHost` port (PyGithub adapter)

## Identity and Permission Model

The agent uses a dedicated bot account. The bot has **read** access to the upstream repository and
**write** access only to its own fork.

| Resource | Upstream | Bot fork |
|----------|----------|----------|
| Metadata | Read | Read |
| Contents | Read | Read/write |
| Pull requests | Read | Read/write |
| Administration | None | None |
| Merge | **Denied** | Not applicable |

Token requirements:

- Fine-grained token or classic token with the minimum repository access described above.
- The token is read from `GITHUB_TOKEN`; it is never stored in SQLite, logs, artifacts, the
  sandbox, or model context.
- For private upstream repositories, the bot MUST be added as a read-only collaborator.
- If the bot has write access to upstream, `run start` MUST refuse to run.
- If GitHub rejects cross-repository PR creation for a private upstream, the run MUST fail with a
  permissions error rather than escalating to upstream write access.

## Fork Lifecycle

1. `GET /repos/{bot}/{repo}` — use the existing fork when present.
2. `POST /repos/{upstream_owner}/{repo}/forks` — create the fork when absent.
3. `POST /repos/{bot}/{repo}/merge-upstream` — sync the fork default branch with upstream before
   creating a work branch. A conflict returns `409`; the run fails with an actionable message.
4. Report the repository as unsupported when forking is disabled or the fork cannot be created.

## Branch and PR Conventions

- Work branch: `agent/<run-id>-<slug>` in the bot fork.
- Base branch: the upstream default branch.
- PR head: `<bot>:agent/<run-id>-<slug>`.
- PR base: upstream default branch.
- PR is created with `"draft": true`.
- Branch names are unique per run; the run ID makes retries idempotent.
- Commit messages use Conventional Commits: `<type>(<scope>): <description>`, at most 72
  characters in the subject.

## Allowed Operations

- `GET /repos/{upstream}` — verify read access and read metadata.
- `GET /repos/{upstream}/commits?per_page=50` — recent history for analysis.
- `GET /repos/{bot}/{repo}` — check the fork.
- `POST /repos/{upstream_owner}/{repo}/forks` — create the fork.
- `POST /repos/{bot}/{repo}/merge-upstream` — sync the fork.
- `POST /repos/{bot}/{repo}/git/refs` — create the work branch.
- `PUT /repos/{bot}/{repo}/contents/{path}` or a git data API commit — write the change.
- `POST /repos/{upstream}/pulls` — create the Draft PR.
- `PATCH /repos/{upstream}/pulls/{number}` — update the PR body only when the token permits;
  otherwise leave the body unchanged and record the skipped update.
- `GET /repos/{upstream}/pulls/{number}` — read PR state.
- `GET /repos/{upstream}/pulls/{number}/reviews` — read reviews.
- `DELETE /repos/{bot}/{repo}/git/refs/heads/{branch}` — clean up an unpublished branch.

## Denied Operations

The adapter MUST NOT expose or call:

- `PUT /repos/{upstream}/pulls/{number}/merge`
- `PUT /repos/{upstream}/pulls/{number}/auto-merge`
- `POST /repos/{upstream}/pulls/{number}/ready_for_review`
- `PATCH /repos/{upstream}/pulls/{number}` with a state change
- Any write to `refs/heads/{default_branch}` on upstream
- Any repository administration or settings endpoint

A contract test MUST assert that the merge, auto-merge, and ready-for-review paths are absent from
the adapter and are never requested.

## Draft PR Body

The body MUST contain these sections:

```markdown
## Summary
## Why this change
## Risk
## Changed files
## Validation
## Guardrails
## Run
## Human action required
```

- `Validation` lists baseline and post-change checks with pass/fail status.
- `Guardrails` states the scope limits, secret-scan result, and protected-path result.
- `Run` links the run ID and report.
- `Human action required` states that the agent will not merge and that a human must review.
- The body MUST NOT contain tokens, credentials, raw environment values, or full check logs.

## Human Decision Sync

`scm-agent sync` performs:

1. `GET /repos/{upstream}/pulls/{number}` — state, draft flag, merged/closed timestamps.
2. `GET /repos/{upstream}/pulls/{number}/reviews` — reviewer, state, submitted time.
3. Record `approved`, `changes_requested`, `commented`, `closed`, or `merged` decisions.
4. When merged or closed, complete the run with outcome `merged` or `closed_unmerged`.
5. Never approve, request changes, close, or merge on behalf of a human.

## Idempotency

- A run has one branch and at most one PR.
- Before creating a PR, query for an open PR with the same head ref; reuse and update it instead of
  creating a duplicate.
- If a previous attempt failed before pushing, delete the local branch and reuse the name.
- If a previous attempt pushed but failed before PR creation, reuse the branch and create the PR.

## Rate Limits and Retries

- Honor `Retry-After` on `403` and `429`.
- Retry `5xx`, timeouts, and connection errors up to three attempts with exponential backoff and
  jitter.
- Do not retry `401`, `403` permission errors, `404`, `409` conflicts, or validation errors.
- Surface rate-limit exhaustion as exit code `5` with the reset time when available.

## Error Mapping

| GitHub condition | Domain error | Run result |
|------------------|--------------|------------|
| `401` invalid token | `AuthenticationError` | failed, exit 5 |
| `403` permission or rate limit | `PermissionError` or `RateLimitError` | failed or retried |
| `404` upstream not found | `RepositoryNotFoundError` | failed, exit 3 |
| `409` fork sync conflict | `ForkConflictError` | failed, exit 7 |
| `422` invalid PR payload | `GitHubValidationError` | failed, exit 5 |
| `5xx` after retries | `GitHubUnavailableError` | failed, exit 5 |

## Security Invariants

- The bot has no upstream write access.
- The adapter has no merge or auto-merge method.
- Tokens are redacted from all logs and errors.
- The sandbox never receives the GitHub token.
- The Draft PR body is rendered from sanitized domain data.
