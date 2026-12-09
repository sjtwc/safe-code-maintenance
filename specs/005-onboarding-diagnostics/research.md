# Phase 0 Research: Onboarding Diagnostics Mode

**Feature**: `005-onboarding-diagnostics`
**Date**: 2026-12-10

No unresolved `NEEDS CLARIFICATION` items remain. The decisions below resolve the technical context
and record the alternatives considered.

## 1. Basis: read-only shallow clone

**Decision**: The diagnostic performs a temporary shallow clone of the default branch into the
existing workspace area, evaluates the clone, and always removes it. The clone is read-only and
runs no repository code.

**Rationale**: Check discovery, dependency detection, protected-path inspection, and file-based
secret scanning need the actual file tree. A clone gives accurate results and reuses existing
components without a parallel GitHub-content API layer.

**Alternatives considered**:
- **GitHub API tree/content only**: avoids a clone but cannot run lockfile consistency checks and
  multiplies API calls and rate-limit handling.
- **Full unshallow clone**: slower and unnecessary for diagnostics.
- **No file inspection**: cannot satisfy check discovery or dependency detection.

## 2. Reuse existing policy and detection components

**Decision**: Reuse `CheckDiscovery`, `DependencyService.detect`, `DetectSecretsScanner`,
`protected_paths`, `Settings`, and `GitWorkspace` rather than reimplementing them.

**Rationale**: A readiness result is only meaningful if it uses the same rules as a real run.
Reuse also keeps behavior aligned when those components evolve.

**Alternatives considered**:
- **Independent diagnostic rules**: risks drift and false confidence.
- **Call the full run pipeline**: executes analysis and possibly the model, which exceeds preflight
  scope.

## 3. Fixed, ordered check catalog

**Decision**: Run a fixed, ordered catalog of checks with stable IDs. The catalog is:
`access`, `registration`, `active_work`, `agent_branches`, `size`, `checks`, `dependencies`,
`protected_paths`, `secrets`, `configuration`, `readiness_caveat`.

**Rationale**: Stable IDs support automation, comparison across runs, and deterministic report
ordering. A fixed order makes human output predictable and remediation prioritization clear.

**Alternatives considered**:
- **Dynamic/plugin checks**: useful later, but unnecessary for version 1.
- **Unordered checks**: reports become hard to compare and test.

## 4. Overall status aggregation

**Decision**: Aggregate results in this order:
`unavailable` if access or the repository cannot be evaluated; otherwise `blocked` if any check
fails with blocking severity; otherwise `ready_with_warnings` if any check warns; otherwise
`ready`.

**Rationale**: Unavailable means “cannot decide”, blocked means “do not onboard yet”, and warnings
mean “onboard with known caveats”. The order prevents a warning from masking a blocker.

**Alternatives considered**:
- **Any failure blocks**: treats missing registration as a failure.
- **Warnings block by default**: makes the diagnostic too strict for normal operational state.
- **Boolean ready/not-ready**: loses actionable nuance.

## 5. Severity and status vocabulary

**Decision**: Each check has a severities value (`info`, `warning`, `blocking`) and a status
(`pass`, `warn`, `fail`, `skip`). `skip` is used when a check cannot run because an earlier
prerequisite failed; the reason explains why.

**Rationale**: Distinguishing severity from result keeps reports consistent and makes aggregation
testable. `skip` avoids pretending a check passed.

**Alternatives considered**:
- **One severity per result**: conflates “failed but informational” with “blocked”.
- **Only pass/fail**: loses warnings and unavailable states.

## 6. Unavailable is distinct from blocked

**Decision**: Access failures, missing/unauthorized repositories, and external timeouts produce
`unavailable`, not `blocked`. They include an actionable reason and do not claim the repository is
unsuitable.

**Rationale**: “Cannot assess” and “assessed as unsuitable” require different operator responses.

**Alternatives considered**:
- **Treat all failures as blocked**: hides whether the problem is the repository or the connection.
- **Treat unavailable as ready**: unsafe.

## 7. Registration is observed, not changed

**Decision**: The diagnostic reports whether the repository is unregistered, registered-active, or
registered-inactive. It never registers, updates, or removes a repository.

**Rationale**: Onboarding diagnostics must work before `repo add` and must not create state.
Registration state changes the remediation text but not the read-only guarantee.

**Alternatives considered**:
- **Auto-register ready repositories**: surprising and violates the read-only contract.
- **Require registration first**: defeats the onboarding use case.

## 8. Active work and agent branches are warnings

**Decision**: An active run, an open Draft PR, or an existing `agent/*` branch is a warning, not a
blocker. The report explains that new work may wait or conflict.

**Rationale**: These are normal transient states, not permanent unsuitability. Blocking would make
the diagnostic unusable during ordinary operation.

**Alternatives considered**:
- **Block on any active work**: too strict and duplicates the run-time concurrency lock.
- **Ignore active work**: hides a real operational caveat.

## 9. Size measured from the cloned tree

**Decision**: Count tracked files and lines from the shallow clone, excluding the workspace’s
sandbox directories, binary files, and the clone metadata. Compare against a configurable
`max_repository_lines` defaulting to 50,000. Over the limit is blocking; above 80% is a warning.

**Rationale**: The existing supported scope is expressed in lines, and a clone is already present.
This is more accurate than GitHub’s KB size and remains bounded by file enumeration.

**Alternatives considered**:
- **GitHub `size` KB only**: too coarse for the line-based scope.
- **No size check**: allows unsupported repositories to pass preflight.

## 10. Dependency detection uses the existing detector

**Decision**: Use `DependencyService.detect` for uv/Poetry lockfile detection and consistency.
Manifest-only repositories (requirements or pyproject without a lockfile) pass with an informational
note. Mixed lockfiles, malformed lockfiles, missing tools, and inconsistent manifest/lockfiles are
blocking with remediation.

**Rationale**: The diagnostic must predict what a real run will accept. The existing detector is
the authority.

**Alternatives considered**:
- **Manifest presence only**: misses inconsistent lockfiles.
- **Parse lockfiles in the diagnostic**: duplicates the detector and can drift.

## 11. Secret scanning is baseline-wide and bounded

**Decision**: Scan tracked text files up to a configurable file cap (default 2,000). Scan lockfiles
and generated/vendor directories only if they are tracked and small. If the cap is exceeded, report
a warning that the scan was truncated. Any finding is blocking with a remediation to remove or
rotate the secret.

**Rationale**: Baseline secrets are a security issue worth fixing before automation. Bounding the
scan keeps the 60-second target and avoids pathological repositories.

**Alternatives considered**:
- **Scan only changed files**: no change exists during onboarding.
- **Unbounded scan**: can exceed the time budget.
- **Ignore secrets**: unsafe.

## 12. Configuration readiness is a check, not a model call

**Decision**: Check that GitHub credentials and bot identity are configured, and that a model and
key are present when the requested goal can require model assistance (`auto` or `bug`). Do not call
the model or the sandbox during a diagnostic.

**Rationale**: Preflight should be fast and deterministic. Configuration presence is enough to flag
a missing setup; a real run validates actual service behavior.

**Alternatives considered**:
- **Call the model**: slow, costly, and unnecessary.
- **Start the sandbox**: exceeds preflight scope and duplicates validation.
- **Ignore model configuration**: a bug-fix run would fail late.

## 13. No repository code execution

**Decision**: The diagnostic never runs tests, build tools, package installs, or repository scripts.
It only reads files and runs read-only dependency-tool consistency checks where available.

**Rationale**: Preflight must be safe on unknown repositories. Running code is reserved for the
sandboxed dry-run or real run.

**Alternatives considered**:
- **Run checks during diagnostics**: unsafe outside the sandbox and too slow.
- **Install dependencies**: unnecessary for readiness.

## 14. Persist redacted evidence and audit events

**Decision**: Persist one `diagnostic_runs` row per request scope and `diagnostic_audit_events`
with start, finish, status, and no-side-effects confirmation. Store the full report JSON, including
check results, in the row. Do not create a run, candidate, change set, or pull request.

**Rationale**: The spec requires an audit trail and retained reports, but diagnostics are not
maintenance runs. A dedicated table avoids overloading run-scoped tables.

**Alternatives considered**:
- **Reuse `runs`**: pollutes run history and concurrency semantics.
- **No persistence**: loses the audit requirement.
- **Per-check tables**: unnecessary normalization for v1.

## 15. Fleet diagnostics use existing groups

**Decision**: `--group` resolves an existing repository group, evaluates each repository
independently, and returns one report plus a summary with ready, ready-with-warnings, blocked, and
unavailable counts. A missing or inactive repository is reported as unavailable/skipped without
stopping the others.

**Rationale**: Groups already model the fleet and are used by schedules. Reuse avoids a parallel
inventory concept.

**Alternatives considered**:
- **Ad-hoc repository lists**: duplicates group management.
- **One combined report without per-repository detail**: not actionable.

## 16. CLI and exit-code contract

**Decision**: Add `repo doctor owner/name` and `repo doctor --group <name>` with `--goal`,
repeatable `--check`, `--json`, `--save`, and `--timeout`. Exit codes: `0` ready, `2`
ready-with-warnings, `4` blocked, `3` unavailable/not found. `--json` emits a stable document with
the report and summary.

**Rationale**: The command lives with repository management, works before registration, and gives
automation a deterministic result.

**Alternatives considered**:
- **`run diagnose`**: implies a maintenance run and may confuse status/history.
- **Separate `doctor` top-level command**: less discoverable for onboarding.
- **Single boolean exit code**: insufficient for automation.

## 17. Redaction applies at construction time

**Decision**: Redact tokens, credentials, private URLs, and secret-scan values before writing the
report row, audit detail, or human/JSON output. The `--save` artifact uses the same redacted report.

**Rationale**: Redacting only at render time risks leaking through another export path. Construct
the retained form safely once.

**Alternatives considered**:
- **Redact on read**: fragile.
- **Rely on secret scanning alone**: does not catch private URLs.

## 18. Timeouts, cleanup, and repeatability

**Decision**: Bound clone depth, file enumeration, secret scanning, and dependency checks with a
configurable diagnostic timeout. Always clean the workspace in a `finally` path. A repeated
diagnostic reflects the new repository state and uses the same check order, producing deterministic
output for the same inputs.

**Rationale**: Diagnostics run on unknown repositories and must not leave state or hang. Stable
ordering and idempotent checks make results comparable.

**Alternatives considered**:
- **No timeout**: a large or slow repository can hang the CLI.
- **Keep the clone for reuse**: leaks disk and risks stale results.
- **Randomized/parallel check order**: complicates deterministic reports.

## 19. Relationship to dry-run

**Decision**: A diagnostic is a fast preflight, not a substitute for dry-run. Every report states
that it does not guarantee a candidate will exist or that validation will pass; those require a
dry-run.

**Rationale**: Preflight checks readiness of setup and policy, while dry-run verifies actual
analysis, change generation, and sandbox validation.

**Alternatives considered**:
- **Merge diagnostics into dry-run**: slower and blurs the two decisions.
- **Present a ready diagnostic as approval**: violates the spec.

## Open Questions

None. All technical context items are resolved, and no `NEEDS CLARIFICATION` markers remain.
