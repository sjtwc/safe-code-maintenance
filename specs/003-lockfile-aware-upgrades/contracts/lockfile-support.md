# Lockfile Support Contract

**Feature**: `003-lockfile-aware-upgrades`

## Supported Pairs

| Manager | Manifest | Lockfile |
|---------|----------|----------|
| uv | `pyproject.toml` (PEP 621) | `uv.lock` |
| Poetry | `pyproject.toml` (Poetry or PEP 621) | `poetry.lock` |

A repository MUST have exactly one supported pair.

## Detection

1. Locate the repository root and the manifest/lockfile pair.
2. Confirm the declared tooling matches the lockfile format.
3. Load the lockfile format version and the installed tool version.
4. Confirm the manifest and lockfile are consistent.
5. Record the manager, tool version, format version, paths, and package count.

If multiple lockfiles or mixed managers are present, the run fails with
`unsupported_lockfile_setup`.

## Consistency Checks

- uv: run the uv lock consistency check without modifying files.
- Poetry: run the Poetry lock consistency check supported by the declared version.
- A missing, unreadable, or inconsistent lockfile fails with `inconsistent_lockfile`.

The agent MUST NOT regenerate an inconsistent lockfile before analysis. The operator must fix the
repository first.

## Unsupported Setups

The following are reported as unsupported for version 1:

- Pipenv (`Pipfile.lock`)
- conda environment files
- requirements-with-hashes lockfiles
- multiple lockfiles or mixed managers
- editable, path, or Git dependencies as the target
- lockfiles above 5 MB or 2,000 packages
- private-index credential changes or source switching
- unsupported lockfile format versions

No Draft PR is created for an unsupported setup.

## Tooling

- The sandbox runs the repository's declared tool version or a compatible pinned version.
- The tool version and lockfile format version MUST be recorded in the dependency snapshot.
- A tool-generated format-version change is rejected unless explicitly supported by policy.
- Package-manager output is captured as an artifact and redacted before persistence.

## Failure Codes

| Code | Meaning |
|------|---------|
| `unsupported_lockfile_setup` | No single supported pair |
| `inconsistent_lockfile` | Manifest and lockfile do not agree |
| `lockfile_too_large` | Size/package-count limit exceeded |
| `unsupported_lockfile_format` | Unknown format version |
| `dependency_tool_unavailable` | Declared tool unavailable in sandbox |
| `dependency_tool_failed` | Tool failed during detection or validation |

All failures end the run without a Draft PR and with an actionable report.
