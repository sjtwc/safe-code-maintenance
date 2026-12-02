# Sandbox Contract

**Feature**: `001-autonomous-code-agent`
**Integration**: Docker Engine 24+ via the `SandboxRunner` port (Docker SDK for Python)

## Trust Boundary

Repository code is untrusted. The sandbox isolates dependency installation and check execution
from the host. The host performs git operations, GitHub API calls, SQLite writes, and model calls;
none of those credentials enter the sandbox.

## Container Image

- Built from `docker/sandbox/Dockerfile`; tagged `scm-agent-sandbox:<version>`.
- Base: Python 3.12 slim image.
- Includes git, build essentials, `pip`, `uv`, and common test tooling.
- Runs as a non-root user (`sandbox`, UID 1000).
- The image is built once and reused; the version is recorded in the run audit event.

## Container Configuration

| Setting | Value |
|---------|-------|
| Workspace mount | Host workspace to `/workspace`, read/write |
| Root filesystem | Read-only |
| `/tmp` | `tmpfs`, 512 MB |
| User | `sandbox` (UID 1000), non-root |
| Capabilities | `--cap-drop ALL` |
| Privilege escalation | `no-new-privileges` |
| Docker socket | Never mounted |
| Host environment | Not inherited; only an allowlist |
| CPU | 2 CPUs |
| Memory | 2048 MB |
| PIDs | 512 |
| Disk | 10 GB workspace limit |
| Network (prepare) | Enabled on a dedicated bridge network |
| Network (verify) | `--network none` |

Allowlisted environment:

```text
HOME=/home/sandbox
PATH=/usr/local/bin:/usr/bin:/bin
PYTHONHASHSEED=0
TZ=UTC
CI=true
```

No host tokens, credentials, SSH keys, or repository secrets are passed in.

## Phases

### Prepare

- Network enabled.
- Installs dependencies using the repository's declared mechanism (`pip install -r
  requirements.txt`, `pip install -e .`, or an explicitly configured command).
- May run static analyzers needed for candidate discovery.
- Output is captured to a sandbox log artifact.
- Timeout: 600 seconds.

### Verify

- `--network none`.
- Runs configured baseline and post-change checks (for example `pytest -q`, `ruff check .`,
  `mypy .`).
- No dependency installation is allowed.
- Output is captured to a check-log artifact.
- Timeout: 600 seconds per check phase.

## Command Execution

- Commands are passed as explicit argument arrays.
- Shell execution is allowed only for operator-configured check commands, which are trusted
  configuration; repository-provided scripts are executed as data, not as shell fragments.
- Working directory is `/workspace`.
- Exit code `0` means success for that command.
- stdout and stderr are captured separately, truncated to a configured limit, redacted, and stored
  as artifacts.

## Outputs

The sandbox returns:

- Exit code.
- Combined duration.
- Captured stdout and stderr artifact references.
- Timeout flag.
- Resource-limit flag (OOM or pid exhaustion).
- Container ID for audit correlation.

## Security Invariants

- No Docker socket.
- No host network namespace.
- No privileged mode.
- No added capabilities.
- No writes outside `/workspace` and `/tmp`.
- No host environment inheritance.
- No GitHub or model credentials.
- The container is removed after every phase, including failure.
- The workspace is retained only long enough to copy artifacts and is then cleaned up.

## Failure Modes

| Condition | Domain error | Run result |
|-----------|--------------|------------|
| Docker unavailable | `SandboxUnavailableError` | failed, exit 5 |
| Image missing | `SandboxImageMissingError` | failed, exit 5 |
| Install command fails | `DependencyInstallError` | failed, exit 6 |
| Check command fails | `ValidationFailedError` | failed or repair attempt |
| Timeout | `SandboxTimeoutError` | failed, exit 8 |
| OOM or pid limit | `SandboxResourceError` | failed, exit 5 |
| Artifact too large | `ArtifactLimitError` | failed, exit 5 |

## Cleanup

- Every container is removed in a `finally` block.
- The dedicated network is removed after the prepare phase.
- Orphan containers from stale runs are removed by `scm-agent recover`.
- No host temp directory remains after artifact extraction and retention purge.
