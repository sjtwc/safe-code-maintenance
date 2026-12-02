# Phase 0 Research: Lockfile-Aware Dependency Upgrades

**Feature**: `003-lockfile-aware-upgrades`
**Date**: 2026-12-03

No unresolved `NEEDS CLARIFICATION` items remain. The decisions below resolve the technical context
and record the alternatives considered.

## 1. Supported lockfile formats: uv and Poetry

**Decision**: Version 1 supports `uv.lock` and `poetry.lock` paired with their standard manifests.
Pipenv, conda, requirements-with-hashes, and mixed-manager repositories are reported as unsupported.

**Rationale**: These are the two most common modern Python lockfile workflows and they expose a
resolved graph that can be parsed deterministically. A bounded format set keeps the parser,
updater, and test matrix reliable.

**Alternatives considered**:
- **Support every Python dependency manager**: broad but multiplies parser and updater complexity.
- **Requirements-with-hashes only**: simpler but does not cover the lockfile workflows the feature
  targets.
- **Pipenv/conda in v1**: viable later, but not required for the first release.

## 2. Detection and consistency checks

**Decision**: Detect a supported lockfile and its manifest by file presence and declared project
metadata. Reject mixed lockfiles, unsupported format versions, and any manifest/lockfile pair that
fails the tool's consistency check before analysis.

**Rationale**: Guessing from a partially consistent pair would produce unsafe or non-reproducible
changes. Failing closed is the only safe default.

**Alternatives considered**:
- **Proceed with a warning**: risks changing an already-inconsistent repository.
- **Regenerate the lockfile before analysis**: hides the inconsistency and changes the baseline.

## 3. Parsing and graph construction

**Decision**: Read TOML with the standard library `tomllib`. Use `tomlkit` only for format-preserving
manifest edits. Build a resolved graph of packages, versions, direct/transitive edges, markers,
extras, sources, and hashes.

**Rationale**: `tomllib` is read-only and sufficient for lockfiles; `tomlkit` preserves manifest
formatting when a constraint must change. A typed graph is the common input for selection, diffing,
validation, and reporting.

**Alternatives considered**:
- **Raw text/regex parsing**: brittle across format versions.
- **Hand-editing lockfiles**: prohibited by the spec and unsafe.
- **Parse only direct dependencies**: cannot support transitive security upgrades.

## 4. Direct versus transitive classification

**Decision**: Classify a package as direct when its name appears in the manifest dependency set;
otherwise it is transitive. Record the dependency chain from the lockfile graph for every
transitive candidate.

**Rationale**: Reviewers need to know whether they are approving a declared dependency or an
indirect resolution. The chain is also necessary for safe transitive upgrades.

**Alternatives considered**:
- **Treat every lockfile package as a candidate**: noisy and unsafe.
- **Only direct dependencies**: misses transitive security fixes.

## 5. Target version selection

**Decision**: Respect manifest constraints, runtime/platform markers, and extras. Default to
same-major upgrades. Exclude pre-release and yanked versions. Allow a major upgrade only for a
security fix or an explicit policy, and always label it high risk.

**Rationale**: Same-major upgrades minimize compatibility risk while still covering patches, minor
releases, and most security fixes. Major changes need human attention.

**Alternatives considered**:
- **Always latest**: high breaking-change risk.
- **Always same-minor**: too restrictive for security and maintenance.
- **Allow pre-releases**: unstable and surprising for maintenance PRs.

## 6. Upgrade application: tool-generated lockfiles

**Decision**: Never hand-edit a lockfile. Use the repository's declared tool to regenerate it:
- uv: `uv lock --upgrade-package <pkg>` for target upgrades; if a direct constraint must change,
  edit the manifest with `tomlkit` first, then regenerate.
- Poetry: `poetry update <pkg>` for target upgrades; if a direct constraint must change, update the
  manifest and regenerate with the declared Poetry workflow.
After regeneration, verify that the resolved target matches the candidate and that the lockfile is
consistent.

**Rationale**: The package manager is the authority on resolution, hashes, markers, and format.
Tool-generated changes are reproducible and avoid corrupt lockfiles.

**Alternatives considered**:
- **Direct lockfile editing**: rejected; breaks hashes and format invariants.
- **`pip install --upgrade` then regenerate**: bypasses the declared resolver.
- **Change the manifest to an exact pin always**: unnecessarily rewrites constraints and can alter
  the project's intended compatibility range.

## 7. Target verification

**Decision**: After regeneration, parse the new lockfile and verify the target package resolves to
the selected version, the manifest and lockfile are consistent, and the lockfile did not change
format or source semantics. Reject the candidate on mismatch.

**Rationale**: Package managers may resolve a different version than requested because of
constraints or shared dependencies. Verification prevents claiming an upgrade that did not happen.

**Alternatives considered**:
- **Trust the command exit code**: insufficient; the resolver may choose a different version.
- **Inspect only the diff**: a diff may show changes without proving the target version.

## 8. Vulnerability evidence

**Decision**: Generate a temporary requirements file from the resolved lockfile and feed it to the
existing `pip-audit` integration. Prioritize security fixes and include the advisory or finding in
the report. Preserve the existing vulnerability data source.

**Rationale**: The existing analyzer already uses `pip-audit`; a generated requirements file lets it
scan lockfile-resolved versions without a new vendor. It covers direct and transitive packages.

**Alternatives considered**:
- **OSV API directly**: adds a new vendor and rate-limit surface.
- **Scan the manifest only**: misses transitive vulnerabilities.
- **Run `pip-audit` on the sandbox environment**: possible, but generating a resolved requirements
  file is simpler and reproducible.

## 9. Diff classification and churn

**Decision**: Compare before/after graphs and classify every change as target, required-transitive,
or unrelated. Allow the target and changes required by its resolution; reject unrelated package
additions/removals, source changes, format-version changes, and hashes without corresponding
version changes. Apply configurable lockfile package/line/size allowances separate from normal
source-file limits.

**Rationale**: Lockfiles are noisy. Reviewers need a small, justified diff, and supply-chain
changes must be explicit rather than incidental.

**Alternatives considered**:
- **Allow all lockfile churn**: hides unrelated update risk.
- **Reject any transitive change**: makes most upgrades impossible.
- **Use the normal source-file line limit**: lockfiles routinely exceed it even for legitimate
  upgrades.

## 10. Validation: install from the updated lockfile

**Decision**: Install from the updated lockfile in the sandbox using the declared tool, verify lock
consistency, then run the configured checks with networking disabled. Reject on install failure,
inconsistency, or check failure.

**Rationale**: The lockfile is the reproducibility contract. Installing from it proves the proposed
resolution works, not just that the manifest parses.

**Alternatives considered**:
- **Install from the manifest**: does not prove lockfile reproducibility.
- **Reuse the old environment**: can mask resolution changes.
- **Run checks with network access**: undermines the sandbox verification boundary.

## 11. Sandbox tooling

**Decision**: Add a pinned Poetry installation to the sandbox image alongside `uv` and pip. Record
the tool and lockfile format versions used for the change.

**Rationale**: The sandbox must be able to regenerate and install from supported lockfiles without
host dependencies. Recording versions makes the change reproducible.

**Alternatives considered**:
- **Use host tooling**: breaks isolation and reproducibility.
- **Use only `uv` for Poetry projects**: not a valid Poetry resolution.
- **Let the target repository install its own tool**: non-deterministic and potentially unsafe.

## 12. Data model and audit

**Decision**: Add `dependency_snapshots` and `dependency_changes` tables. Store the resolved graph
before and after, tool/format versions, changed packages, chains, reasons, risk, churn
classification, and selection. Add lockfile limits to guardrail snapshots. Raw lockfile diffs and
validation logs remain artifacts.

**Rationale**: Structured evidence supports reports, filtering, audit, and future analysis without
parsing large JSON blobs on every query. Artifacts keep large diffs out of the database.

**Alternatives considered**:
- **Store everything in `candidates.evidence`**: simple but hard to query and audit.
- **Store raw lockfiles in SQLite**: unbounded database growth.

## 13. Guardrails

**Decision**: Treat lockfiles as a special change class. Normal source-file scope limits apply to
non-lockfile changes; lockfile changes are bounded by `max_lockfile_packages`, `max_lockfile_lines`,
and `max_lockfile_size_mb`. Protected paths and secret scanning remain unchanged.

**Rationale**: Lockfiles legitimately produce large diffs, but unbounded churn is unsafe. A separate
allowance keeps reviews practical without weakening normal scope limits.

**Alternatives considered**:
- **Exempt lockfiles entirely**: unsafe.
- **Apply normal line limits**: blocks legitimate upgrades.
- **Only count changed packages**: misses large unwanted content changes.

## 14. Security and redaction

**Decision**: Preserve package sources and never switch indexes. Redact credentials, tokens, and
private source URLs from logs, artifacts, model context, and reports. Do not send raw lockfiles to
the model when a graph summary is sufficient.

**Rationale**: Lockfiles can contain private index URLs and credentials. The model does not need
them to propose a version change, and reports must be safe to share.

**Alternatives considered**:
- **Send the full lockfile to the model**: unnecessary exposure.
- **Allow source rewrites**: supply-chain risk.
- **Store raw lockfiles unredacted**: sensitive data leakage.

## 15. Integration with the existing analyzer

**Decision**: Keep the existing requirements/pyproject analyzer for repositories without a
supported lockfile. `DependencyAnalyzer` dispatches to a lockfile-aware strategy when a supported
lockfile is detected. `RunService` delegates lockfile-aware installation and application to a
`DependencyService`.

**Rationale**: Preserves current behavior for simple repositories and avoids a risky rewrite of the
existing path.

**Alternatives considered**:
- **Replace the existing analyzer entirely**: unnecessary regression risk.
- **Require a lockfile for every repository**: breaks existing support.

## 16. Failure and reporting behavior

**Decision**: Fail closed with stable reason codes: unsupported lockfile, inconsistent lockfile, no
compatible version, resolution conflict, tool failure, target mismatch, unrelated churn, source
change, validation failure, and missing checks. Create no PR for any blocked outcome.

**Rationale**: Actionable reasons are required by the spec and are necessary for operators to fix
the repository or adjust policy.

**Alternatives considered**:
- **Open a PR with a warning**: violates the no-unsafe-proposal rule.
- **Silently skip**: hides maintenance gaps.

## 17. Performance and limits

**Decision**: Parse lockfiles in one pass, cap supported lockfiles at 5 MB and 2,000 packages, build
adjacency maps rather than repeated scans, and keep diffing linear in package count. Benchmark parse
and diff paths in CI.

**Rationale**: The graph is bounded and read multiple times during selection/diff/reporting. A
single parse and indexed lookups keep the feature within the existing run budget.

**Alternatives considered**:
- **Re-parse the lockfile for every query**: unnecessary CPU and I/O.
- **Unbounded lockfile support**: memory and latency risk.

## 18. Testing strategy

**Decision**: Unit-test detection, parsers, graph construction, version selection, diff
classification, and failure paths with uv/Poetry fixtures. Contract-test the adapter and report
shapes. Integration-test lockfile installation and validation in the sandbox. End-to-end test the
Draft PR flow with a local repository and fake host/model. Use a fake package-manager runner for
deterministic unit tests.

**Rationale**: Lockfile parsing and diffing are deterministic and should be exhaustively unit-tested.
The sandbox/e2e layers prove the tool-generated files actually install and validate.

**Alternatives considered**:
- **Live package-manager tests only**: slow and network-dependent.
- **Unit tests only**: would not prove installation from the generated lockfile.
- **Manually inspect lockfiles**: not repeatable.

## Open Questions

None. All technical context items are resolved, and no `NEEDS CLARIFICATION` markers remain.
