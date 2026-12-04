# Dry-Run Report Contract

**Feature**: `004-dry-run-analysis`

## Report Access

```bash
scm-agent run report <run-id>
scm-agent run report <run-id> --format json
```

The report is available for every dry-run, including no-candidate, validation-failed,
guardrail-blocked, unsupported, interrupted, and execution-error outcomes.

## Required Fields

The report and `dry-run-report.md` artifact MUST include:

- run ID, repository, mode (`dry_run`), trigger, requested by, start, finish, and duration;
- analysis outcome and a human-readable reason;
- candidates considered and the selected candidate;
- candidate rationale, risk, confidence, and direct/transitive status;
- proposed diff and changed files;
- scope, protected-path, secret-scan, and lockfile guardrail results;
- baseline and post-change validation results;
- package manager/tool version and lockfile format for lockfile-aware candidates;
- dependency chain, old/new versions, and advisory evidence when available;
- delivery preview: proposed PR title, body, branch name, and base branch;
- explicit statements that no branch, commit, push, fork, or Draft PR was created, and that the
  upstream default branch was unchanged.

## Delivery Preview

The preview MUST be clearly labelled as a preview and MUST NOT contain:

- a live pull-request URL;
- a delivered/completed-PR status;
- a merge or approval statement;
- a link that implies the change is already available for review.

The preview uses the same section structure as a real Draft PR body:

```markdown
## Summary
## Why this change
## Dependency chain
## Risk
## Changed files
## Validation
## Guardrails
## Run
## Human action required
```

The `Run` section states `Mode: dry-run` and that no PR exists. The `Human action required` section
states that a human must start a real run to deliver the change.

## Labeling

- The markdown report starts with `# Dry-Run Analysis: <run-id>`.
- JSON includes `"mode": "dry_run"` and `"delivery": null`.
- A dry-run is never presented as a Draft PR or completed delivery.

## Redaction

Before persistence or export, redact:

- tokens (`ghp_*`, `pypi-*`, bearer tokens);
- URL userinfo and secret query parameters;
- private index URLs and source credentials;
- environment values and secret-scan findings.

The report MUST NOT include raw logs, environment variables, or unredacted lockfile content.

## Artifacts

| Artifact | Contents |
|----------|----------|
| `dry-run-report.md` | Rendered report and delivery preview |
| `dry-run-diff.txt` | Redacted proposed diff |
| `baseline-0.log` | Redacted baseline validation log |
| `post-change-<attempt>.log` | Redacted post-change validation log |

Artifacts follow the existing artifact retention policy.

## Blocked Outcomes

| Outcome | Report | PR |
|---------|--------|----|
| `analysis_completed` | Yes | None |
| `no_candidate` | Yes | None |
| `validation_failed` | Yes, with failed checks | None |
| `guardrail_blocked` | Yes, with violations | None |
| `unsupported_repository` | Yes, with actionable reason | None |
| `execution_error` | Yes, with safe error code | None |
| `interrupted` | Yes, with stage | None |

## Audit

Record `run.created` (with mode), `dry_run.started`, `dry_run.previewed`, `dry_run.completed`, and
`dry_run.interrupted` when applicable. Completion details include
`remote_side_effects: false`, the outcome, the duration, and the report artifact path.
