"""Vulnerability evidence built from a resolved lockfile graph."""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scm_agent.analyzers.lockfiles.redaction import redact
from scm_agent.analyzers.lockfiles.tooling import CommandRunner, run_command
from scm_agent.domain.dependencies import DependencyGraph, normalize_package_name


@dataclass(frozen=True)
class Vulnerabilities:
    findings: dict[str, list[str]] = field(default_factory=dict)

    @property
    def names(self) -> set[str]:
        return set(self.findings)

    def for_package(self, name: str) -> list[str]:
        return self.findings.get(normalize_package_name(name), [])


def requirements_from_graph(graph: DependencyGraph) -> str:
    """Render a deterministic requirements file without editable or path packages."""

    lines: set[str] = set()
    for package in graph.packages:
        if package.source in {"editable", "path", "git", "virtual", "directory"}:
            continue
        if not package.version or package.version == "0.0.0":
            continue
        lines.add(f"{package.name}=={package.version}")
    return "\n".join(sorted(lines)) + ("\n" if lines else "")


def _advisory_text(vulnerability: dict[str, Any]) -> str:
    identifier = vulnerability.get("id") or vulnerability.get("alias") or "advisory"
    fixes = vulnerability.get("fix_versions") or []
    suffix = f" (fix: {', '.join(str(fix) for fix in fixes)})" if fixes else ""
    return redact(f"{identifier}{suffix}")


def find_vulnerabilities(
    graph: DependencyGraph,
    *,
    runner: CommandRunner = run_command,
    timeout: int = 120,
) -> Vulnerabilities:
    """Run the existing pip-audit integration against lockfile-resolved versions."""

    requirements = requirements_from_graph(graph)
    if not requirements.strip():
        return Vulnerabilities()
    with tempfile.TemporaryDirectory(prefix="scm-agent-audit-") as directory:
        path = Path(directory) / "requirements.txt"
        path.write_text(requirements, encoding="utf-8")
        result = runner(
            Path(directory), ["pip-audit", "-r", str(path), "--format", "json"], timeout
        )
    if result.exit_code not in {0, 1} or not result.stdout.strip():
        return Vulnerabilities()
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return Vulnerabilities()

    entries: list[Any] = []
    if isinstance(payload, list):
        entries = payload
    elif isinstance(payload, dict) and isinstance(payload.get("dependencies"), list):
        entries = payload["dependencies"]

    findings: dict[str, list[str]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if not isinstance(name, str):
            continue
        advisories = [
            _advisory_text(item) for item in entry.get("vulns", []) or [] if isinstance(item, dict)
        ]
        if advisories:
            findings.setdefault(normalize_package_name(name), []).extend(advisories)
    return Vulnerabilities(findings=findings)
