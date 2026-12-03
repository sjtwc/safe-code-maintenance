from __future__ import annotations

from scm_agent.analyzers.lockfiles.vulnerabilities import (
    find_vulnerabilities,
    requirements_from_graph,
)
from scm_agent.domain.dependencies import DependencyGraph, DependencyPackage
from scm_agent.domain.enums import DependencyManager
from tests.fixtures.lockfile_builders import FakeAuditRunner


def graph(*packages: DependencyPackage) -> DependencyGraph:
    return DependencyGraph(
        manager=DependencyManager.UV,
        tool_version="uv 0.9.0",
        format_version="1",
        manifest_path="pyproject.toml",
        lockfile_path="uv.lock",
        packages=list(packages),
    )


def test_requirements_exclude_editable_and_path_packages() -> None:
    value = graph(
        DependencyPackage(name="requests", version="2.31.0"),
        DependencyPackage(name="local", version="0.0.0", source="editable"),
        DependencyPackage(name="tool", version="1.0.0", source="path"),
    )
    assert requirements_from_graph(value) == "requests==2.31.0\n"


def test_find_vulnerabilities_parses_pip_audit_output() -> None:
    value = graph(DependencyPackage(name="urllib3", version="2.0.7"))
    runner = FakeAuditRunner({"urllib3": ["CVE-2024-0001"]})
    findings = find_vulnerabilities(value, runner=runner)
    assert findings.names == {"urllib3"}
    assert "CVE-2024-0001" in findings.for_package("URLLib3")


def test_find_vulnerabilities_handles_no_requirements() -> None:
    value = graph(DependencyPackage(name="local", version="0.0.0", source="editable"))
    assert find_vulnerabilities(value, runner=FakeAuditRunner()).names == set()
