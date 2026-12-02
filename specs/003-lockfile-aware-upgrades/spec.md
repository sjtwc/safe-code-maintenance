# Feature Specification: Lockfile-Aware Dependency Upgrades

**Feature Branch**: `003-lockfile-aware-upgrades`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "Lockfile-aware dependency upgrades"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Upgrade a Direct Dependency in a Lockfile-Managed Repository (Priority: P1)

A maintainer runs the agent against a repository whose dependencies are pinned by a supported
lockfile. The agent identifies an outdated direct dependency, selects a compatible newer version,
updates the declared constraint and lockfile together using the repository's declared dependency
tooling, validates the result by installing from the updated lockfile and running the repository's
checks, and opens a Draft PR with the evidence.

**Why this priority**: Direct dependency upgrades are the most common and reviewable maintenance
change. Doing them correctly requires the manifest and lockfile to move together.

**Independent Test**: On a fixture repository with a supported lockfile and one outdated direct
dependency, start a run and confirm that both the manifest and lockfile change coherently, the
updated lockfile installs successfully, checks pass, and a Draft PR is created while the upstream
default branch remains unchanged.

**Acceptance Scenarios**:

1. **Given** a supported manifest and lockfile that are in sync, **When** an eligible direct
   dependency upgrade exists, **Then** the agent updates the manifest constraint only when needed
   and regenerates the lockfile with the repository's declared tooling.
2. **Given** the updated lockfile, **When** validation runs, **Then** installation from the
   lockfile succeeds and all configured checks pass before a Draft PR is created.
3. **Given** the repository already has an unsupported or ambiguous lockfile, **When** a run
   starts, **Then** the run reports an actionable reason and creates no PR.
4. **Given** the upgrade resolves to a version outside the declared constraint, **When** the agent
   evaluates the candidate, **Then** the candidate is rejected.

---

### User Story 2 - Upgrade a Transitive Dependency Safely (Priority: P2)

A maintainer wants a vulnerable transitive dependency upgraded even though it is not declared
directly. The agent identifies the dependency chain that brings it in, proposes a compatible
upgrade, and explains the chain and risk in the Draft PR.

**Why this priority**: Security fixes frequently live in transitive dependencies. Without lockfile
awareness, the agent cannot safely resolve or explain them.

**Independent Test**: Use a fixture repository where a vulnerable transitive dependency is pinned
by a supported lockfile. Confirm the agent identifies the dependency chain, proposes a compatible
version, updates the lockfile without adding or removing dependencies, and explains the change in
the Draft PR.

**Acceptance Scenarios**:

1. **Given** a vulnerable transitive dependency, **When** a compatible version exists, **Then** the
   agent proposes the minimal lockfile change that resolves the vulnerability.
2. **Given** the proposed change, **When** the report is rendered, **Then** it shows the dependency
   chain, the old and new resolved versions, and the security rationale.
3. **Given** the transitive upgrade would add, remove, or replace an unrelated package, **When** the
   agent evaluates the change, **Then** the change is rejected.
4. **Given** the vulnerability can only be fixed by a major upgrade, **When** the agent evaluates
   it, **Then** the change is marked high risk and still requires passing checks and human review.

---

### User Story 3 - Review Lockfile-Consistent Evidence (Priority: P3)

A reviewer can see why the dependency was selected, whether it was direct or transitive, the
resolved version, the constraint change, the lockfile diff, the dependency chain, the validation
results, and the remaining risk. The report distinguishes intentional lockfile changes from
unrelated churn.

**Why this priority**: Lockfile diffs are noisy. Reviewers need a concise explanation of what
changed and why before trusting the Draft PR.

**Independent Test**: After a lockfile-aware upgrade, inspect the Draft PR and run report. Confirm
that the manifest and lockfile diffs, dependency chain, validation results, and risk are present,
and that unrelated lockfile changes are absent.

**Acceptance Scenarios**:

1. **Given** a completed lockfile-aware upgrade, **When** the reviewer opens the Draft PR, **Then**
   the body shows the selected dependency, direct or transitive status, old and new versions, the
   constraint change, validation, and risk.
2. **Given** a lockfile change, **When** the reviewer inspects the evidence, **Then** only the
   target dependency and required transitive updates are changed.
3. **Given** an unsupported lockfile or resolution conflict, **When** the reviewer inspects the
   run, **Then** the reason is actionable and no PR exists.
4. **Given** the repository's manifest and lockfile were already inconsistent, **When** the run
   starts, **Then** the run stops with a reason instead of guessing.

---

### User Story 4 - Enforce Lockfile Safety Policy (Priority: P4)

The agent preserves the lockfile format, sources, hashes, markers, and extras. It does not add or
remove dependencies, switch package sources, hand-edit lockfiles, or silently change the supported
runtime/platform range. Major upgrades and lockfile churn are bounded by policy.

**Why this priority**: Uncontrolled lockfile changes can introduce supply-chain risk, break
reproducibility, or silently change the dependency graph.

**Independent Test**: Attempt an upgrade that would switch a package source, hand-edit the
lockfile, add a new dependency, or exceed the lockfile churn allowance. Confirm the change is
blocked and no Draft PR is created.

**Acceptance Scenarios**:

1. **Given** a proposed upgrade, **When** the lockfile is regenerated, **Then** the file format,
   hashes, markers, extras, and package sources are preserved.
2. **Given** an upgrade that would add, remove, or replace an unrelated package, **When** the
   guardrail evaluates it, **Then** the change is blocked with a reason.
3. **Given** an upgrade that would switch a package source or index, **When** the guardrail
   evaluates it, **Then** the change is blocked.
4. **Given** lockfile churn beyond the configured allowance, **When** the guardrail evaluates it,
   **Then** the change is blocked or reported for human review.
5. **Given** pre-release or yanked versions, **When** the agent selects a candidate, **Then** those
   versions are excluded unless an explicit policy allows them.
6. **Given** any lockfile-aware run, **When** it reaches delivery, **Then** it creates at most one
   Draft PR and never merges.

---

### Edge Cases

- The manifest and lockfile are out of sync before the run.
- The repository has multiple lockfiles or a mix of dependency managers.
- The lockfile format is unsupported or uses an unsupported format version.
- The declared package manager is unavailable or fails in the sandbox.
- The lockfile contains private indexes, credentials, editable installs, path dependencies, or Git
  dependencies.
- The target version is yanked, pre-release, or incompatible with the runtime/platform markers.
- The dependency has multiple resolved versions for different markers or extras.
- The upgrade requires a major version or a transitive dependency upgrade.
- The updated lockfile changes unrelated packages, sources, hashes, or format.
- The updated lockfile installs but the repository checks fail.
- The repository has no checks, so validation cannot be established.
- The lockfile diff exceeds the churn allowance.
- The package manager itself would be upgraded or its lockfile format would change.
- The default branch moves while the run is in progress.
- A concurrent or scheduled run already targets the same repository.
- The vulnerability database changes during the run.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST detect whether a repository uses a supported manifest and lockfile
  pair and MUST report unsupported or mixed setups with an actionable reason.
- **FR-002**: The system MUST verify that the manifest and lockfile are consistent before analysis
  and MUST stop without a PR when they are not.
- **FR-003**: The system MUST parse the resolved dependency graph, including direct and transitive
  dependencies, resolved versions, constraints, markers, extras, sources, and dependency chains.
- **FR-004**: The system MUST identify upgrade candidates for outdated direct dependencies and for
  vulnerable direct or transitive dependencies.
- **FR-005**: The system MUST respect declared constraints, runtime version markers, platform
  markers, and extras when selecting a target version.
- **FR-006**: The system MUST exclude pre-release and yanked versions by default.
- **FR-007**: The system MUST default to same-major upgrades and MUST allow a major upgrade only
  when it is a security fix or an explicit policy permits it.
- **FR-008**: The system MUST update the manifest constraint only when necessary and MUST
  regenerate the lockfile using the repository's declared dependency tooling.
- **FR-009**: The system MUST NOT hand-edit lockfile entries.
- **FR-010**: The system MUST preserve the lockfile format, hashes, markers, extras, and package
  sources.
- **FR-011**: The system MUST NOT add, remove, or replace unrelated dependencies, and MUST NOT
  switch package sources or indexes.
- **FR-012**: The system MUST install from the updated lockfile in the sandbox and run the
  repository's configured checks.
- **FR-013**: The system MUST reject a proposal when installation fails, checks fail, a resolution
  conflict remains, or the manifest and lockfile are inconsistent after the change.
- **FR-014**: The system MUST report whether the dependency is direct or transitive, the old and
  new versions, the constraint change, the dependency chain, the security or maintenance reason,
  the risk, and the validation results.
- **FR-015**: The system MUST distinguish intentional lockfile changes from unrelated churn and MUST
  reject unrelated churn.
- **FR-016**: The system MUST apply a configurable lockfile churn allowance separate from the normal
  source-file scope limits.
- **FR-017**: The system MUST prioritize security fixes over non-security outdated upgrades and MUST
  include advisory or vulnerability evidence when available.
- **FR-018**: The system MUST create at most one Draft PR per run and MUST NOT merge, enable
  auto-merge, or mark a PR ready for review.
- **FR-019**: The system MUST record the package manager/tool version and lockfile format version
  used for the change.
- **FR-020**: The system MUST fail closed when the package manager is unavailable, the lockfile
  cannot be regenerated, or the change cannot be reproduced.
- **FR-021**: The system MUST use deterministic candidate ranking and MUST record rejected
  candidates with reasons.
- **FR-022**: The system MUST keep private-index credentials and source URLs out of logs,
  artifacts, and model context.
- **FR-023**: The system MUST apply the same lockfile-aware behavior to manual, scheduled, and
  multi-repository runs.
- **FR-024**: The system MUST audit the lockfile change set, selected candidate, validation, and
  rejection reasons.
- **FR-025**: The system MUST reject a lockfile upgrade that would change the supported runtime or
  platform range without explicit policy and human review.
- **FR-026**: When no supported manifest/lockfile pair or no eligible candidate exists, the run MUST
  stop with a reason and create no PR.
- **FR-027**: If the repository has no discoverable checks, the run MUST report that validation
  cannot be established and create no PR.
- **FR-028**: The system MUST preserve the existing human-merge and guardrail guarantees for every
  lockfile-aware run.

### Key Entities *(include if feature involves data)*

- **Dependency Manifest**: The declared dependency constraints and supported runtime/platform range.
- **Lockfile**: The resolved dependency graph, including versions, hashes, markers, extras, and
  sources.
- **Resolved Dependency**: A package version in the lockfile, including whether it is direct or
  transitive and the chain that brings it in.
- **Upgrade Candidate**: A proposed dependency upgrade, including the target version, reason,
  confidence, risk, and dependency chain.
- **Lockfile Change Set**: The manifest change, lockfile change, resolved dependency graph, and
  intentional/incidental churn classification.
- **Validation Result**: Installation-from-lockfile and repository-check results.
- **Upgrade Report**: The reviewer-facing explanation of what changed, why, the chain, risk, and
  evidence.
- **Lockfile Policy**: Supported formats, churn allowance, major-upgrade rules, source restrictions,
  and pre-release/yanked rules.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 95% of supported lockfile-managed repositories with an eligible direct dependency
  produce a Draft PR within the existing 15-minute target.
- **SC-002**: 100% of lockfile-aware Draft PRs contain a coherent manifest and lockfile change and
  pass installation-from-lockfile validation plus configured checks.
- **SC-003**: Zero lockfile-aware Draft PRs contain unrelated dependency additions, removals, source
  changes, or unrelated package churn.
- **SC-004**: 100% of unsupported, ambiguous, or inconsistent lockfile setups report an actionable
  reason and create no PR.
- **SC-005**: Zero major upgrades occur without a security justification or explicit policy.
- **SC-006**: 95% of eligible security-related dependency upgrades produce a Draft PR.
- **SC-007**: In a sample of 20 lockfile-aware PRs, at least 90% of maintainers judge the dependency
  chain, constraint change, and risk explanation sufficient to review without additional context.
- **SC-008**: Zero lockfile-aware runs merge, enable auto-merge, mark a PR ready for review, or write
  to an upstream default branch.
- **SC-009**: 100% of lockfile-aware reports include old and new versions, direct/transitive status,
  dependency chain, validation, and risk.
- **SC-010**: Zero lockfile-aware runs expose private-index credentials, tokens, or source secrets in
  logs, artifacts, or model context.

## Assumptions

- Version 1 supports `uv.lock` and `poetry.lock`; Pipenv, conda, and requirements-with-hashes
  lockfiles are reported as unsupported.
- A repository uses one supported manifest/lockfile pair and one dependency manager.
- The manifest and lockfile are committed and in sync at the start of the run.
- The declared dependency manager is available in the sandbox and can regenerate the lockfile.
- Network access is available during dependency installation; verification runs offline.
- Vulnerability evidence uses the project's existing vulnerability data source; no new vendor is
  required.
- Same-major upgrades are the default; major upgrades require a security fix or explicit policy.
- Pre-release and yanked versions are excluded by default.
- The change does not add, remove, or replace unrelated dependencies and does not switch package
  sources.
- The lockfile churn allowance is configurable and separate from normal source-file scope limits.
- Existing Draft-PR-only delivery, human merge, scheduling, multi-repository groups, and guardrail
  rules are unchanged.
- Repositories remain within the existing 50,000-line and single-repository scope.
- Monorepos, multiple lockfiles, editable/path/Git dependencies, and private-index credential
  changes are out of scope for version 1.
