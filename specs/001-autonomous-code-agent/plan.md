# Implementation Plan: Autonomous Code Maintenance Agent

**Branch**: `001-autonomous-code-agent` | **Date**: 2026-12-02 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-autonomous-code-agent/spec.md`

## Summary

Build a CLI-first, single-repository maintenance agent. A LangGraph state machine drives
analysis, candidate selection, sandboxed validation, and Draft PR creation. The control plane
runs on the host (git, GitHub API, SQLite) while all repository code executes in a hardened
Docker sandbox. Delivery is fork-based: the agent has read access to the upstream repository and
write access only to its own fork, so it cannot push to or merge the upstream default branch.
The run terminates at `awaiting_human`; a separate sync command records human decisions. No merge
endpoint is implemented or called.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: LangGraph; `langchain-openai` (OpenAI-compatible chat model); Pydantic
v2; Typer; SQLAlchemy 2.0; Alembic; PyGithub; Docker SDK for Python; `detect-secrets`;
`structlog`; `tenacity`; `pydantic-settings`; `packaging`; `pip-audit`. Development: pytest,
pytest-cov, pytest-asyncio, `responses`, `freezegun`, ruff, mypy.

**Storage**: SQLite 3.35+ (WAL, foreign keys, partial indexes) via SQLAlchemy 2.0; Alembic
migrations; check logs and artifacts on the local filesystem under `var/artifacts/<run-id>/`.

**Testing**: pytest with unit, contract, integration, and end-to-end suites; `responses` for
GitHub HTTP fixtures; fake model, sandbox, clock, and ID adapters; Docker-marked integration
tests; coverage gate at 80%.

**Target Platform**: Linux or macOS workstation/CI runner with Docker Engine 24+; GitHub.com;
Python 3.12.

**Project Type**: Single Python CLI application with a service layer and adapters; no web
frontend.

**Performance Goals**: CLI read commands (status/list/report) p95 <200 ms and DB reads p95
<50 ms; `run start` validates prerequisites and begins streaming stages within 2 s; 90% of runs on
repositories under 50k LOC reach a Draft PR within 15 minutes; sandbox start <10 s; DB writes p95
<20 ms; host process memory <512 MB; sandbox limits 2 CPU, 2 GB RAM, 512 pids, 10 GB disk.

**Constraints**: One active run per repository and at most 4 concurrent runs; Python repositories
only in v1; repositories up to 50k LOC; no merge, auto-merge, ready-for-review, or upstream
default-branch write; fork-based delivery with least-privilege credentials; sandbox has no Docker
socket and no host secrets; verification runs offline after dependency installation; no secrets
in logs, artifacts, or model context.

**Scale/Scope**: One operator and one repository per run; up to 4 concurrent runs; 90-day run
retention and 30-day artifact retention (configurable); GitHub.com only; no organization-wide,
monorepo, scheduled, or multi-tenant operation in v1.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Gate | Result | Evidence |
|------|--------|----------|
| I. Code Quality | PASS | ruff + ruff-format + mypy strict in CI; ports-and-adapters boundaries; public interfaces documented; configuration through environment variables; no dead code or secrets. |
| II. Testing Standards | PASS | pytest unit, contract, integration, and end-to-end suites; deterministic fakes; Docker tests marked; coverage gate 80%; unit suite target <60 s. |
| III. User Experience Consistency | PASS | CLI-only product: one command grammar, shared output formatter, consistent terminology, human-readable and `--json` output, explicit empty/error states for list/status/report, actionable errors without raw stack traces, progress on stderr, `NO_COLOR` support, and no color-only meaning. WCAG 2.1 AA web criteria are not applicable to terminal output, but equivalent keyboard-only and screen-reader-friendly behavior is required. |
| IV. Performance Requirements | PASS | Budgets defined above and verified by CI benchmarks for CLI read commands and DB queries; run-time and sandbox budgets measured in end-to-end tests. No network API is exposed in v1, so the CLI read surface is the measured user-facing latency contract. |
| Quality Gates | PASS | CI enforces lint, type checks, tests, coverage, secret scanning, commitizen, and performance smoke checks. |
| Development Workflow | PASS | Spec-first workflow, Constitution Check in plan, tasks phase next, PR review, and Conventional Commits for this project and for agent-generated commits. |
| Complexity | PASS | No constitution violations. Complexity Tracking is intentionally empty. |

**Gate result**: PASS. No violations require justification.

**Post-design re-check (Phase 1)**: PASS. The design adds no violation: the fork-based delivery
model strengthens the no-merge guarantee, the sandbox keeps untrusted code out of the host, the
SQLite model preserves auditability, and the CLI contract keeps the UX and performance gates
testable.

## Project Structure

### Documentation (this feature)

```text
specs/001-autonomous-code-agent/
├── plan.md              # This file (/speckit.plan command output)
├── research.md          # Phase 0 output (/speckit.plan command)
├── data-model.md        # Phase 1 output (/speckit.plan command)
├── quickstart.md        # Phase 1 output (/speckit.plan command)
├── contracts/           # Phase 1 output (/speckit.plan command)
│   ├── cli.md
│   ├── github.md
│   ├── run-state.md
│   └── sandbox.md
└── tasks.md             # Phase 2 output (/speckit.tasks command - NOT created here)
```

### Source Code (repository root)

```text
pyproject.toml
uv.lock
alembic.ini
.env.example
README.md
migrations/
└── versions/

src/scm_agent/
├── __init__.py
├── __main__.py
├── config.py
├── logging.py
├── cli/
│   ├── app.py
│   ├── output.py
│   └── commands/
│       ├── repo.py
│       ├── run.py
│       ├── sync.py
│       └── admin.py
├── domain/
│   ├── enums.py
│   ├── models.py
│   ├── errors.py
│   ├── ports.py
│   └── state_machine.py
├── agent/
│   ├── graph.py
│   ├── state.py
│   ├── nodes/
│   │   ├── validate_access.py
│   │   ├── analyze_repository.py
│   │   ├── select_candidate.py
│   │   ├── prepare_workspace.py
│   │   ├── baseline_validation.py
│   │   ├── apply_change.py
│   │   ├── guardrail_review.py
│   │   ├── post_change_validation.py
│   │   └── create_draft_pr.py
│   └── prompts/
│       ├── system.md
│       ├── bug_fix.md
│       └── dependency_upgrade.md
├── services/
│   ├── run_service.py
│   ├── decision_sync_service.py
│   ├── recovery_service.py
│   └── audit_service.py
├── adapters/
│   ├── github/
│   │   ├── client.py
│   │   └── permissions.py
│   ├── sandbox/
│   │   ├── docker_runner.py
│   │   └── workspace.py
│   ├── persistence/
│   │   ├── db.py
│   │   ├── models.py
│   │   └── repositories.py
│   ├── artifacts/
│   │   └── local_store.py
│   ├── model/
│   │   └── client.py
│   ├── checks/
│   │   ├── discovery.py
│   │   └── runner.py
│   └── secrets/
│       └── scanner.py
├── analyzers/
│   ├── dependencies.py
│   └── bug_fixes.py
├── policies/
│   ├── guardrails.py
│   └── protected_paths.py
└── workers/
    └── runner.py

docker/
└── sandbox/
    ├── Dockerfile
    └── entrypoint.sh

tests/
├── unit/
├── contract/
├── integration/
├── e2e/
└── fixtures/
```

**Structure Decision**: A single Python project using ports-and-adapters. The control plane
(CLI, LangGraph orchestration, domain services, SQLite, GitHub, host git) is separated from the
execution plane (Docker sandbox that installs dependencies and runs repository checks). This keeps
untrusted repository code out of the host process while leaving orchestration testable with
deterministic fakes. There is no frontend or network API in v1.

## Complexity Tracking

No violations. The Constitution Check passes without exceptions, so no complexity entries are
recorded.
