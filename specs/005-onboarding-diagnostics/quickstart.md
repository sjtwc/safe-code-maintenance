# Quickstart: Onboarding Diagnostics Mode

**Feature**: `005-onboarding-diagnostics`
**Purpose**: Validate single-repository and fleet readiness assessments, actionable findings, and
the read-only guarantee.

## Prerequisites

- The agent is installed and configured (`uv sync`, `.env` set).
- A GitHub token with read access to the target repositories is available.
- For deterministic local validation, use fixture repositories and the fake GitHub host.
- No write access is required or used.

## 1. Ready Repository

```bash
uv run scm-agent repo doctor owner/uv-fixture
uv run scm-agent repo doctor owner/uv-fixture --goal deps
```

Expected:

- overall status `READY`;
- all checks pass or are informational;
- dependency detection recognizes `uv.lock` and confirms consistency;
- at least one check is discovered or supplied;
- no repository is registered as a side effect;
- no branch, commit, push, fork, PR, review, or configuration change exists.

## 2. Assess an Unregistered Repository

```bash
uv run scm-agent repo list
uv run scm-agent repo doctor owner/not-registered
uv run scm-agent repo list
```

Expected: the diagnostic succeeds, reports `registered: false`, and the repository list is
unchanged.

## 3. Blocked: No Discoverable Checks

Use a fixture with no tests directory and no configured checks.

```bash
uv run scm-agent repo doctor owner/no-checks
```

Expected:

- overall status `BLOCKED` and exit code `4`;
- the `checks` check fails with a reason;
- remediation says to add a tests directory or pass `--check`;
- `next_actions` includes the remediation;
- no writes occur.

## 4. Blocked: Unsupported or Inconsistent Dependencies

```bash
uv run scm-agent repo doctor owner/inconsistent-uv
uv run scm-agent repo doctor owner/mixed-lockfiles
```

Expected:

- overall status `BLOCKED`;
- the `dependencies` check names the unsupported or inconsistent setup;
- remediation explains how to fix or which managers are supported;
- no manifest or lockfile is modified.

## 5. Warnings: Active Work or Existing Branches

Run while the repository has an active run or an open Draft PR:

```bash
uv run scm-agent repo doctor owner/busy-repo
```

Expected:

- overall status `READY_WITH_WARNINGS` and exit code `2`;
- `active_work` and/or `agent_branches` warn;
- warnings do not hide any blocking finding;
- no work is cancelled or modified.

## 6. Secret or Protected-Path Findings

```bash
uv run scm-agent repo doctor owner/secret-fixture
```

Expected:

- the `secrets` check fails with a blocking finding;
- the report names the file and detector, never the secret value;
- protected-path presence is informational and does not block by itself;
- no writes occur.

## 7. Fleet Assessment

```bash
uv run scm-agent group create eval --repo owner/a --repo owner/b --repo owner/missing
uv run scm-agent repo doctor --group eval
uv run scm-agent repo doctor --group eval --json
```

Expected:

- one report per repository;
- the missing repository is `UNAVAILABLE` with a reason;
- the other repositories are still assessed;
- the summary shows ready, warning, blocked, and unavailable counts that sum to the total;
- no runs or PRs are created.

## 8. JSON and Exit Codes

```bash
uv run scm-agent repo doctor owner/uv-fixture --json
echo $?
```

Expected: the JSON contains `diagnostic_id`, `mode`, `scope`, `overall_status`, `checks`,
`next_actions`, `caveat`, and `remote_side_effects: false`. Exit code matches the status
(`0` ready, `2` warnings, `3` unavailable, `4` blocked).

## 9. Verify Read-Only Safety

For any diagnostic:

1. The repository registration list is unchanged.
2. No fork was created or changed.
3. No branch, commit, or push exists.
4. No Draft PR, review, or comment exists.
5. The upstream default branch SHA is unchanged.
6. No configuration value changed.
7. The diagnostic workspace no longer exists.
8. Only the redacted report and audit records remain.
9. No tokens, credentials, private URLs, or secret values appear in output.

## 10. `--save`

```bash
uv run scm-agent repo doctor owner/uv-fixture --save
```

Expected: a redacted diagnostic report is retained; no run or PR is created; the report follows the
existing artifact retention policy.

## 11. Run the Test Suite

```bash
uv run pytest tests/unit/services/test_diagnostic_service.py
uv run pytest tests/unit/services/test_diagnostic_checks.py
uv run pytest tests/contract/test_cli_repo_doctor.py
uv run pytest tests/integration/test_diagnostic_ready.py
uv run pytest tests/integration/test_diagnostic_blocked.py
uv run pytest tests/integration/test_diagnostic_fleet.py
uv run pytest tests/security/test_diagnostic_redaction.py
uv run pytest -m "docker or e2e"
```

## Troubleshooting

| Symptom | Check |
|---------|-------|
| `unavailable` | Repository name, token access, network, rate limits |
| `BLOCKED` on checks | `--check` values or test/lint setup |
| `BLOCKED` on dependencies | Lockfile consistency, supported manager, tool availability |
| `BLOCKED` on secrets | Remove or rotate the finding before onboarding |
| Warning on active work | Wait for the run/PR to finish or review it |
| Report missing | `--save` was not requested or retention removed it |

## References

- [spec.md](./spec.md) — user scenarios, requirements, success criteria
- [plan.md](./plan.md) — architecture and constitution check
- [research.md](./research.md) — design decisions
- [data-model.md](./data-model.md) — report and audit schema
- [contracts/diagnostic-checks.md](./contracts/diagnostic-checks.md)
- [contracts/diagnostic-report.md](./contracts/diagnostic-report.md)
- [contracts/fleet-diagnostics.md](./contracts/fleet-diagnostics.md)
- [contracts/read-only-safety.md](./contracts/read-only-safety.md)
