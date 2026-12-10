from __future__ import annotations

from pathlib import Path

from scm_agent.domain.enums import DiagnosticStatus
from scm_agent.services.dependency_service import DependencyService
from tests.fixtures.diagnostics import build_diagnostic_service, make_diagnostic_repo
from tests.fixtures.lockfile_builders import FakeCommandRunner

_LOCK = """version = 1
revision = 1

[[package]]
name = "requests"
version = "{version}"
source = {{ registry = "https://pypi.org/simple" }}
"""


def _files(lock_version: str) -> dict[str, str]:
    return {
        "pyproject.toml": (
            '[project]\nname = "demo"\nversion = "0.1.0"\n'
            'dependencies = ["requests==2.32.0"]\n\n'
            '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
        ),
        "uv.lock": _LOCK.format(version=lock_version),
        "tests/test_ok.py": "def test_ok():\n    assert True\n",
    }


def test_inconsistent_lockfile_is_blocked_and_repeats_after_fix(tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, _files("2.31.0"), name="upstream")
    broken = DependencyService(
        runner=FakeCommandRunner(consistency_ok=False),
        pypi_fetcher=lambda _name: None,
    )
    service, _store, _diagnostic_store, _scheduling, _host = build_diagnostic_service(
        tmp_path, upstream, dependency_service=broken
    )
    report = service.diagnose_repository("upstream", "repo")
    assert report.status is DiagnosticStatus.BLOCKED
    dependency = next(check for check in report.checks if check.id == "dependencies")
    assert dependency.status.value == "fail"
    assert dependency.remediation

    (upstream / "uv.lock").write_text(_LOCK.format(version="2.32.0"), encoding="utf-8")
    import subprocess

    subprocess.run(["git", "add", "."], cwd=upstream, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "build: fix lockfile"],
        cwd=upstream,
        check=True,
        capture_output=True,
    )
    fixed = DependencyService(
        runner=FakeCommandRunner(consistency_ok=True),
        pypi_fetcher=lambda _name: None,
    )
    service, _store, _diagnostic_store, _scheduling, _host = build_diagnostic_service(
        tmp_path, upstream, dependency_service=fixed
    )
    assert service.diagnose_repository("upstream", "repo").status is DiagnosticStatus.READY
