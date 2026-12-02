from __future__ import annotations

from pathlib import Path

from scm_agent.analyzers.dependencies import DependencyAnalyzer


def _fetcher(version: str) -> dict[str, object]:
    return {"info": {"version": version}}


def test_same_major_upgrade_candidate(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("demo==1.0.0\n", encoding="utf-8")
    analyzer = DependencyAnalyzer(
        pypi_fetcher=lambda name: _fetcher("1.1.0"),
        pip_audit_runner=lambda workspace: set(),
    )
    candidates = analyzer.find_candidates("run-1", tmp_path)
    assert len(candidates) == 1
    assert candidates[0].evidence["latest"] == "1.1.0"
    assert candidates[0].risk.value == "medium"


def test_major_upgrade_requires_security_fix(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("demo==1.0.0\n", encoding="utf-8")
    safe = DependencyAnalyzer(
        pypi_fetcher=lambda name: _fetcher("2.0.0"),
        pip_audit_runner=lambda workspace: set(),
    )
    assert safe.find_candidates("run-1", tmp_path) == []
    secure = DependencyAnalyzer(
        pypi_fetcher=lambda name: _fetcher("2.0.0"),
        pip_audit_runner=lambda workspace: {"demo"},
    )
    candidates = secure.find_candidates("run-1", tmp_path)
    assert len(candidates) == 1
    assert candidates[0].risk.value == "high"
    assert candidates[0].evidence["security"] is True


def test_pyproject_dependency_candidate(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo-project"\nversion = "0.1.0"\ndependencies = ["demo==1.0.0"]\n',
        encoding="utf-8",
    )
    analyzer = DependencyAnalyzer(
        pypi_fetcher=lambda name: _fetcher("1.0.1"),
        pip_audit_runner=lambda workspace: set(),
    )
    candidates = analyzer.find_candidates("run-1", tmp_path)
    assert len(candidates) == 1
    assert candidates[0].evidence["source"] == "pyproject.toml"
