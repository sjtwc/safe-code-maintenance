# Validation and Report Contract

**Feature**: `003-lockfile-aware-upgrades`

## Validation

1. Install from the updated lockfile in the sandbox using the declared tool.
2. Run the lock consistency check.
3. Run the repository's configured checks with networking disabled.
4. Record the install result, lock check, each check result, duration, and artifact references.

A run MUST fail without a Draft PR when:

- the lockfile cannot be installed;
- the lockfile is inconsistent with the manifest;
- a configured check fails;
- the repository has no discoverable checks;
- the sandbox or tool is unavailable.

## Report Fields

The run report and Draft PR body MUST include:

- manager, tool version, and lockfile format version;
- direct or transitive status;
- old and new versions;
- constraint change, if any;
- dependency chain for transitive upgrades;
- reason: security or outdated;
- security/advisory evidence when available;
- risk level;
- changed packages and churn classification;
- lockfile diff summary and artifact link;
- validation results;
- known limitations;
- a statement that the agent did not merge, enable auto-merge, mark ready for review, or write to
  the upstream default branch.

## PR Body Sections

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

## Blocked Outcomes

| Outcome | PR |
|---------|----|
| Unsupported lockfile | None |
| Inconsistent manifest/lockfile | None |
| No compatible version | None |
| Resolution conflict | None |
| Target mismatch | None |
| Unrelated churn/source change | None |
| Install or check failure | None |
| Missing checks | None |
| Successful validation | One Draft PR |

## Security

- Private index credentials, tokens, and source URLs MUST be redacted from reports, logs, artifacts,
  and model context.
- The report MUST NOT include raw environment values or secret-bearing lockfile content.
- The agent MUST NOT change package sources or add new indexes.
- Secret scanning applies to the diff and report.

## Audit

Record detection, consistency check, candidate selection, application, diff classification, target
verification, validation, blocked outcomes, and the final delivery decision in the run audit trail.
