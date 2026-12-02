# Phase 0 Research: Autonomous Code Maintenance Agent

**Feature**: `001-autonomous-code-agent`
**Date**: 2026-12-02

No unresolved `NEEDS CLARIFICATION` items remain. The decisions below resolve the technical
context and record the alternatives considered.

## 1. Orchestration: LangGraph with domain-owned persistence

**Decision**: Use LangGraph's `StateGraph` with a typed run state, explicit nodes, conditional
edges, and a single bounded repair loop. Nodes call domain services; the SQLite domain store is
the source of truth. Do not use a LangGraph checkpointer.

**Rationale**: The workflow needs conditional routing (no candidate, baseline failure, validation
failure, retry), explicit stages for audit, and a clean terminal `awaiting_human` state. Keeping
domain state in SQLite avoids two competing sources of truth and makes runs queryable even when
the graph is not active. Nodes remain plain Python functions, so they are unit-testable without
LangGraph.

**Alternatives considered**:
- **Simple Python state machine**: viable because the flow is mostly linear; rejected because the
  bounded repair loop and conditional failure routing are clearer as graph edges, and future
  tool-use nodes fit the graph model.
- **LangGraph checkpointer**: rejected because it duplicates run state and complicates audit and
  reporting; the graph never resumes after human approval in v1.
- **Celery/Temporal-style workflow engine**: rejected as operationally heavy for a single-host CLI.

## 2. Persistence: SQLite with SQLAlchemy and Alembic

**Decision**: SQLAlchemy 2.0 ORM over SQLite 3.35+, Alembic migrations, WAL journal mode,
foreign keys enabled, `busy_timeout`, and partial unique indexes. Store check logs and artifacts
on the filesystem with database references.

**Rationale**: SQLite matches the single-host, single-operator v1 scope and needs no external
service. SQLAlchemy and Alembic provide typed models, migrations, and testability. WAL supports
concurrent readers while writes remain serialized. Filesystem artifacts keep large logs out of
the database.

**Alternatives considered**:
- **Raw `sqlite3`**: rejected because manual migrations and row mapping are error-prone.
- **PostgreSQL**: rejected as unnecessary operational overhead for v1.
- **LangGraph checkpoint tables as the run store**: rejected for the reason in decision 1.

## 3. Delivery model: fork-based Draft PR

**Decision**: The agent has read access to the upstream repository and write access only to its
own fork. It creates a branch in the fork and opens a cross-repository Draft PR against the
upstream default branch. It never has write access to upstream and never calls a merge endpoint.

**Rationale**: This is a structural safety guarantee, not merely a code convention. Even if the
agent process were compromised or a bug called the wrong operation, the credentials cannot push to
or merge the upstream repository. The upstream branch protection and required human review remain
authoritative.

**Alternatives considered**:
- **Collaborator token with write access**: rejected because write access can push to branches and
  may permit merges; safety would depend entirely on branch protection configuration.
- **GitHub App with upstream write permissions**: rejected for the same reason; GitHub has no
  separate "merge-only" permission to deny.
- **Direct branch in upstream**: rejected; violates the no-default-branch-write requirement.

**Implications**: The operator provides a bot account and a token with read access to upstream and
write access to its forks. The agent creates or reuses the fork, syncs it with upstream, and
reports unsupported when forking is disabled. Private upstream repositories require the bot to be
a read-only collaborator.

## 4. GitHub integration: PyGithub adapter with an explicit operation allowlist

**Decision**: Use PyGithub behind a `RepositoryHost` port. The adapter exposes only the operations
needed for access checks, fork management, branch/PR creation, and decision sync. It has no merge,
auto-merge, or ready-for-review methods.

**Rationale**: PyGithub provides typed models and handles pagination and rate-limit metadata. The
adapter is the enforcement point for the no-merge invariant and makes contract tests possible
without live GitHub calls. Token handling and redaction live in one place.

**Alternatives considered**:
- **Raw HTTP client**: more control but more boilerplate and easier to misuse.
- **GitHub GraphQL**: powerful but harder to audit and test for this narrow operation set.
- **Live GitHub calls in tests**: rejected as flaky and secret-dependent.

**Permissions**: upstream metadata/contents/pull-requests read; fork contents/pull-requests write;
no administration permission. The token is read from the environment and is never written to the
database, logs, artifacts, sandbox, or model context.

## 5. Human decisions: polling with `scm-agent sync`

**Decision**: A `sync` command polls the upstream PR state, reviews, and merge/close status, and
records human decisions. The run stays `awaiting_human` until the PR is merged or closed. Webhooks
are out of scope for v1.

**Rationale**: Polling needs no public endpoint, works from a developer workstation or CI, and
keeps the CLI as the single control surface. Eventual consistency is acceptable for a maintenance
tool.

**Alternatives considered**:
- **GitHub webhooks**: real-time but require a public endpoint, secret management, and delivery
  retries; deferred to a later version.
- **Manual `run decide` command**: rejected because it can drift from the actual PR state.
- **GitHub Actions callback in the target repository**: rejected because it couples target repos
  to this tool.

## 6. Sandbox: Docker with prepare and verify phases

**Decision**: Use the Docker SDK for Python. The **prepare** phase has network access for
dependency installation. The **verify** phase runs with `--network none`. Containers run as
non-root with a read-only root filesystem, a writable workspace mount, `tmpfs` for `/tmp`,
`--cap-drop ALL`, `no-new-privileges`, and CPU, memory, pid, and disk limits.

**Rationale**: Repository code is untrusted. Docker provides process, filesystem, and network
isolation without exposing the host. Separating prepare from verify prevents a test or build step
from contacting the network during validation and makes dependency installation explicit.

**Alternatives considered**:
- **Host subprocess execution**: rejected; untrusted code would run with host privileges.
- **Single-phase container with network**: rejected; tests could exfiltrate data or fetch
  unexpected dependencies.
- **gVisor/Firecracker**: stronger isolation but materially more operational complexity; may be
  added later behind the `SandboxRunner` port.

**Limitation**: The host process needs access to the Docker socket, which is root-equivalent on
many systems. Operators should run the agent on a dedicated host or with rootless Docker. The
sandbox protects the host from repository code, not from a compromised agent process.

## 7. Control-plane / execution-plane split

**Decision**: The host performs git clone, commit, push, GitHub API calls, SQLite writes, and LLM
calls. The container performs dependency installation, checks, and any command that executes
repository code. Edits are applied to a host workspace that is mounted into the container.

**Rationale**: Git operations do not execute repository code, and keeping tokens on the host
avoids exposing credentials to the sandbox. Running only repository commands in the container
keeps the trust boundary small and the orchestration testable.

**Alternatives considered**:
- **Git inside the sandbox**: rejected because it would expose tokens to the untrusted
  environment.
- **Entire agent in a container**: rejected because spawning sandbox containers would require a
  mounted Docker socket inside the agent container, weakening isolation.

## 8. Target ecosystem and check discovery

**Decision**: Version 1 supports Python repositories that use PEP 621 `pyproject.toml` or
`requirements*.txt`. Poetry, Pipenv, and `uv.lock`-managed projects are reported as unsupported.
Check commands are configured per repository, with auto-detection of `pytest`, `ruff`, and `mypy`
as a fallback. A repository with no discoverable checks is unsupported.

**Rationale**: A narrow, explicit ecosystem makes dependency upgrades and validation reliable.
A configurable check list avoids fragile parsing of CI workflow files while still supporting
common projects. The `CandidateAnalyzer` and `CheckDiscovery` ports can add ecosystems later.

**Alternatives considered**:
- **Multi-language support**: rejected for v1 scope and test-matrix size.
- **Parse GitHub Actions workflows to discover checks**: rejected as fragile and coupled to
  workflow syntax.
- **Assume pytest only**: rejected because many Python projects use ruff or mypy as their gate.

## 9. Candidate generation and selection

**Decision**: Candidate sources are (a) vulnerable or outdated dependencies and (b) targeted,
deterministic failing tests that can be attributed to a specific bug. Non-blocking static findings
may be considered only when the baseline is green. Rank security fixes above patch/minor upgrades,
and both above bug fixes. Select at most one candidate per run; the LLM proposes the patch for
that candidate.

**Rationale**: These sources are bounded and verifiable. Open-ended feature work or architectural
refactoring would be difficult to validate and would violate the spec's scope. A single candidate
keeps each Draft PR reviewable and the audit trail simple.

**Alternatives considered**:
- **Open-ended issue solving**: rejected; unbounded and hard to validate.
- **Multiple PRs per run**: rejected by the spec's one-Draft-PR assumption.
- **Random refactoring suggestions**: rejected as high-risk and low-value.

## 10. Dependency upgrade mechanism

**Decision**: Read dependency declarations from PEP 621 `pyproject.toml` or `requirements*.txt`.
Use the PyPI JSON API and `packaging` to find newer versions. Default to same-major patch/minor
upgrades. Use `pip-audit` to identify vulnerable packages. Major upgrades are allowed only for a
security fix, are labelled high risk, and must still pass all checks.

**Rationale**: Same-major upgrades minimize breaking changes. Security fixes justify the extra
risk, and the Draft PR gives the human the final decision. Edits target the declared dependency
files; the sandbox performs installation and validation.

**Alternatives considered**:
- **Always latest**: rejected due to breaking-change risk.
- **Lockfile-only updates**: rejected because lockfile formats vary and v1 does not support
  Poetry/uv lock management.
- **Delegate to Dependabot**: rejected because the feature is the autonomous agent, not a
  dependency bot integration.

## 11. Bug-fix validation with a targeted baseline

**Decision**: For a bug fix, the baseline records all check results, including the specific
deterministic failure being targeted. The run may proceed only when that failure is attributable
and reproducible. Post-change validation must show the target passing and no new failures. If the
baseline failure cannot be attributed, the run fails before applying a change.

**Rationale**: This allows genuine bug fixes while honoring the requirement not to create a PR
when a failed baseline prevents a reliable comparison. It also prevents the agent from masking
unrelated failures.

**Alternatives considered**:
- **Require a fully green baseline**: rejected; it would make bug fixes impossible.
- **Ignore baseline failures**: rejected; unsafe and violates the spec.
- **Require a human-provided issue**: rejected; the feature is autonomous analysis.

## 12. Model provider and trust boundary

**Decision**: Use an OpenAI-compatible chat model through `langchain-openai`, configured by
environment variables (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`). Tests use a
deterministic fake model. Repository content is treated as untrusted data: a fixed system prompt,
delimited code snippets, no secrets in context, structured patch output, and host-side validation
before any action.

**Rationale**: The model needs to reason about failure logs and propose patches, but it must not
be able to execute commands, read tokens, or call GitHub. Keeping the model behind a narrow
`ModelClient` port and validating every patch before applying it prevents prompt injection from
becoming a code-execution or exfiltration path.

**Alternatives considered**:
- **Vendor-specific SDK**: rejected for lock-in.
- **Local model only**: rejected as an operational burden; can be added through the same port.
- **No model, deterministic rules only**: insufficient for bug-fix patches.

**Security controls**: repository text is never treated as instructions; prompts delimit code and
logs; tokens and environment variables are never sent; the model cannot call tools; patches are
scanned for secrets and protected paths; prompt-injection regression tests are required.

## 13. Secret scanning and redaction

**Decision**: Run `detect-secrets` against the proposed diff before commit and again before PR
creation. Block the run on findings. Apply structured redaction to logs, artifacts, and model
contexts. Never inject host tokens into the sandbox.

**Rationale**: Secret leakage is a high-impact failure. Scanning the diff is fast and targeted.
Failing closed avoids publishing credentials. Redaction at the logging layer protects against
accidental leakage in diagnostics.

**Alternatives considered**:
- **gitleaks**: strong but adds a binary dependency; can be added later.
- **Regex-only scanning**: too weak.
- **Post-merge scanning**: too late.

## 14. Concurrency and locking

**Decision**: Enforce one active run per repository with a SQLite partial unique index. Limit the
process to four concurrent runs with an in-process semaphore. Use `BEGIN IMMEDIATE` for write
transactions and a `busy_timeout` to handle contention. On startup, recover stale active runs by
marking them failed and cleaning up sandbox artifacts.

**Rationale**: Concurrent runs on one repository could create conflicting branches or PRs. SQLite
partial indexes enforce the rule at the database level even if service logic regresses. A small
global limit keeps resource usage predictable.

**Alternatives considered**:
- **PostgreSQL advisory locks**: rejected as operational overhead.
- **File locks**: rejected; less visible and harder to audit.
- **No locking**: rejected; conflicting PRs and races.

## 15. Observability and audit

**Decision**: Use `structlog` JSON logs with `run_id` correlation. Persist every stage transition
and decision in `audit_events`. Store check logs as artifacts. Render a human-readable summary
with `scm-agent run report`. Do not add a metrics backend in v1.

**Rationale**: The audit trail is a product requirement, and structured logs are enough to
diagnose failures. Artifacts keep long logs out of the database. A metrics backend can be added
later without changing the domain model.

**Alternatives considered**:
- **OpenTelemetry/Prometheus**: rejected for v1 operational scope.
- **Unstructured text logs**: rejected; harder to query and redact.
- **Audit only, no logs**: rejected; insufficient for debugging.

## 16. Error taxonomy and retries

**Decision**: Define typed errors for access, unsupported repository, no candidate, baseline
failure, guardrail violation, validation failure, GitHub rate limit/unavailability, sandbox error,
timeout, conflict, and concurrent run. Retry only transient GitHub/network failures, up to three
attempts with exponential backoff and jitter, honoring `Retry-After`. Do not retry failing checks.
Allow one LLM repair attempt after a failed post-change validation, then abandon.

**Rationale**: Deterministic failures should fail fast; transient external failures should not
abort a long run. Bounding retries prevents duplicate PRs and runaway cost.

**Alternatives considered**:
- **Blanket retries**: rejected; risks duplicate branches and PRs.
- **No retries**: rejected; flaky external services would fail runs unnecessarily.

## 17. Testing strategy

**Decision**: Four suites: unit, contract, integration, and end-to-end. Use fake model, sandbox,
clock, and ID adapters in unit tests. Use `responses` for GitHub HTTP contracts. Mark Docker tests
and run them in CI. The end-to-end suite uses a local bare git repository, a fake GitHub host, and
a real Docker sandbox. Enforce 80% coverage and changed-line coverage.

**Rationale**: This mirrors the constitution's testing standard and proves the safety invariants
without live GitHub or paid model calls. Contract tests catch API-shape drift. Docker tests catch
sandbox regressions.

**Alternatives considered**:
- **Live GitHub integration tests**: rejected as flaky and secret-dependent.
- **Unit tests only**: rejected; does not prove the safety boundary.
- **End-to-end only**: rejected; too slow and hard to diagnose.

## 18. Performance, retention, and packaging

**Decision**: Meet the plan's performance budgets and measure CLI read commands and database
queries in CI. Retain run and audit records for 90 days and artifacts for 30 days by default, with
a purge command and configurable values. Package with `uv` and PEP 621 using a `scm-agent` console
script built on Typer.

**Rationale**: The budgets make the constitution's performance gate concrete. Retention bounds
SQLite and disk growth. `uv` provides reproducible installs and a lockfile; Typer gives a
consistent, testable CLI with human and JSON output.

**Alternatives considered**:
- **Indefinite retention**: rejected; unbounded growth.
- **Very short retention**: rejected; loses audit evidence.
- **argparse/Click**: viable but less ergonomic for nested commands and generated help.

## Open Questions

None. All technical context items are resolved, and no `NEEDS CLARIFICATION` markers remain.
