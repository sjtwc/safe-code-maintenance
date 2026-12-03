# Lockfile-Aware Dependency Upgrades

The agent upgrades dependencies for repositories pinned by a supported Python lockfile. It moves
the manifest and lockfile together with the repository's declared tooling, then installs from the
updated lockfile before opening a Draft PR.

## Supported setups

| Manager | Manifest | Lockfile |
|---------|----------|----------|
| uv | `pyproject.toml` | `uv.lock` |
| Poetry | `pyproject.toml` | `poetry.lock` |

A repository must contain exactly one supported pair. Pipenv, conda, requirements-with-hashes,
multiple lockfiles, and mixed managers are reported as unsupported and produce no PR.

## What the agent does

1. Detects the manager, tool version, and lockfile format version.
2. Verifies that the manifest and lockfile are consistent. An inconsistent pair fails closed.
3. Parses the resolved graph, including direct and transitive packages, versions, sources, hashes,
   markers, extras, and dependency chains.
4. Selects at most one candidate. Security fixes are prioritized, direct dependencies are preferred
   over transitive ones, pre-release and yanked versions are excluded, and same-major upgrades are
   the default.
5. Edits the manifest only when the target is outside the current constraint.
6. Regenerates the lockfile with `uv lock --upgrade-package` or `poetry update`, then re-checks
   consistency and verifies that the target resolved to the selected version.
7. Classifies every lockfile difference as `target`, `required_transitive`, or `unrelated`.
   Unrelated churn, source changes, format changes, and hash-only changes fail closed.
8. Installs from the updated lockfile in the sandbox (`uv sync --frozen` or
   `poetry install --sync`) and runs the repository checks.
9. Opens one Draft PR with the dependency chain, old and new versions, constraint change, risk,
   churn classification, and validation results.

## Safety policy

- Lockfiles are never hand-edited.
- Package sources and indexes are preserved.
- Dependencies are not added, removed, or replaced unless required by the target's resolution.
- Major upgrades are allowed only for a security fix or explicit policy and are labelled `high`
  risk.
- Lockfile churn is bounded separately from source-file limits.
- The agent never merges, enables auto-merge, marks a PR ready for review, or writes to the
  upstream default branch.

## Configuration

| Setting | Default | Purpose |
|---------|---------|---------|
| `SCM_MAX_LOCKFILE_PACKAGES` | `50` | Maximum changed packages allowed in the lockfile diff |
| `SCM_MAX_LOCKFILE_LINES` | `1000` | Maximum changed lockfile lines |
| `SCM_MAX_LOCKFILE_SIZE_MB` | `5` | Maximum supported lockfile size |
| `SCM_DEPENDENCY_TOOL_TIMEOUT_SECONDS` | `300` | Timeout for detection and regeneration commands |

The normal `MAX_FILES_CHANGED` and `MAX_LINES_CHANGED` limits continue to apply to non-lockfile
changes only.

## Failure codes

| Code | Meaning |
|------|---------|
| `unsupported_lockfile_setup` | No single supported manifest/lockfile pair |
| `inconsistent_lockfile` | The manifest and lockfile disagree |
| `lockfile_too_large` | The lockfile exceeds the size limit |
| `unsupported_lockfile_format` | Unknown or unsupported lockfile format |
| `no_compatible_version` | No eligible version satisfies the policy |
| `target_not_resolved` | The resolver selected a different version |
| `resolution_conflict` | The resolver could not produce a consistent graph |
| `unrelated_churn` | The diff contains unrelated package or hash changes |
| `source_change` | A package source or index changed |
| `lockfile_format_changed` | The lockfile format version changed |
| `dependency_tool_failed` | The declared tool failed to regenerate the lockfile |

All failures end the run without a Draft PR and with an actionable reason in `run report`.

## Sandbox tooling

The sandbox image installs pinned `uv` and `poetry`. The install phase uses the lockfile, and the
verification phase runs with networking disabled. The manager and lockfile format versions are
recorded in the dependency snapshot and audit trail.

## Inspecting evidence

```bash
uv run scm-agent run report <run-id>
uv run scm-agent run report <run-id> --format json
```

The report includes the `dependency_snapshot` and `dependency_changes` records. Raw tool output and
the classified diff are stored as run artifacts with credentials redacted.
