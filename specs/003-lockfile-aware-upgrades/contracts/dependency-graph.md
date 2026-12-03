# Dependency Graph Contract

**Feature**: `003-lockfile-aware-upgrades`

## Graph Model

A resolved dependency graph contains:

- **Root**: the repository project.
- **Packages**: name, version, source, hashes, markers, extras, and dependencies.
- **Edges**: parent-to-child relationships from the lockfile.
- **Direct set**: package names declared in the manifest.
- **Chains**: the path from the root or a direct dependency to each transitive package.

```json
{
  "manager": "uv",
  "tool_version": "0.x",
  "format_version": "1",
  "packages": [
    {
      "name": "requests",
      "version": "2.31.0",
      "direct": true,
      "source": "registry",
      "hashes": ["sha256:..."],
      "markers": [],
      "extras": [],
      "dependencies": ["urllib3", "certifi"]
    }
  ],
  "edges": [["root", "requests"], ["requests", "urllib3"]]
}
```

## Parsing Rules

- Use a single pass over the lockfile; do not re-parse per query.
- Preserve package source, hashes, markers, and extras.
- Multiple resolved versions for different markers/extras are separate nodes keyed by
  name + version + marker context.
- Do not include development-only packages in the direct set unless they are in the selected
  manifest scope.
- Do not infer a dependency unless the lockfile declares the edge.
- Keep the graph bounded by the 5 MB / 2,000-package limit.

## Candidate Selection

1. Prefer security findings over non-security outdated packages.
2. Prefer direct dependencies over transitive dependencies when both are eligible.
3. Prefer low-risk same-major patch/minor releases over higher-risk releases.
4. Exclude pre-release and yanked versions by default.
5. Respect constraints, runtime/platform markers, and extras.
6. Allow a major upgrade only for a security fix or explicit policy, labelled `high` risk.
7. Select at most one candidate per run.

Tie-breaking is deterministic by package name, then version.

## Candidate Evidence

Each candidate records:

- package name and kind (direct/transitive);
- current and target versions;
- current and target constraints;
- dependency chain;
- reason (security/outdated) and advisory evidence when available;
- risk level;
- confidence;
- source/lockfile paths;
- snapshot identifier.

## Rejections

| Code | Meaning |
|------|---------|
| `no_compatible_version` | No version satisfies constraints/markers |
| `target_not_resolved` | The resolver chose a different version |
| `major_upgrade_not_allowed` | Major upgrade without security/policy justification |
| `pre_release_not_allowed` | Candidate is a pre-release |
| `yanked_version` | Candidate is yanked |
| `dependency_graph_too_large` | Graph exceeds the supported limit |

## Determinism

For the same manifest, lockfile, vulnerability data, and policy, candidate ranking and selection
MUST be deterministic. External model variability is limited to patch generation, not selection.
