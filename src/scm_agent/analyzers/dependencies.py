from __future__ import annotations

import json
import subprocess
import tomllib
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import requests
from packaging.requirements import InvalidRequirement, Requirement
from packaging.version import InvalidVersion, Version

from scm_agent.domain.enums import CandidateKind, RiskLevel
from scm_agent.domain.models import CandidateChange, utc_now

if TYPE_CHECKING:
    from scm_agent.services.dependency_service import DependencyService

PypiFetcher = Callable[[str], dict[str, Any] | None]


def _default_pypi_fetcher(name: str) -> dict[str, Any] | None:
    try:
        response = requests.get(f"https://pypi.org/pypi/{name}/json", timeout=10)
        if response.status_code != 200:
            return None
        data = response.json()
        return data if isinstance(data, dict) else None
    except requests.RequestException:
        return None


def _tail(value: str, limit: int = 400) -> str:
    return value[-limit:]


class DependencyAnalyzer:
    def __init__(
        self,
        *,
        pypi_fetcher: PypiFetcher | None = None,
        pip_audit_runner: Callable[[Path], set[str]] | None = None,
        lockfile_service: DependencyService | None = None,
    ) -> None:
        self._pypi = pypi_fetcher or _default_pypi_fetcher
        self._pip_audit = pip_audit_runner or self._default_pip_audit
        self._lockfiles = lockfile_service

    def find_candidates(self, run_id: str, workspace: Path) -> list[CandidateChange]:
        if self._lockfiles is not None:
            lockfile_candidates = self._lockfiles.find_candidates(run_id, workspace)
            if lockfile_candidates is not None:
                return lockfile_candidates
        requirements = self._read_requirements(workspace)
        pyproject = self._read_pyproject(workspace)
        vulnerable = self._pip_audit(workspace)
        candidates: list[CandidateChange] = []
        for name, current, source, location in [*requirements, *pyproject]:
            if current is None:
                continue
            payload = self._pypi(name)
            if not payload:
                continue
            try:
                current_version = Version(current)
            except InvalidVersion:
                continue
            is_security = name.lower() in vulnerable
            latest = self._candidate_version(payload, current_version, is_security)
            if latest is None or latest <= current_version:
                continue
            same_major = latest.major == current_version.major
            if not same_major and not is_security:
                continue
            if latest.major > current_version.major:
                risk = RiskLevel.HIGH
            elif latest.minor > current_version.minor:
                risk = RiskLevel.MEDIUM
            else:
                risk = RiskLevel.LOW
            confidence = 0.9 if is_security else (0.75 if risk is RiskLevel.LOW else 0.65)
            candidates.append(
                CandidateChange(
                    id=str(uuid.uuid4()),
                    run_id=run_id,
                    kind=CandidateKind.DEPENDENCY_UPGRADE,
                    target=f"{name}=={latest}",
                    summary=f"Upgrade {name} from {current_version} to {latest}",
                    rationale=(
                        "Security-relevant dependency upgrade"
                        if is_security
                        else f"Newer {risk.value}-risk release is available"
                    ),
                    confidence=confidence,
                    risk=risk,
                    evidence={
                        "package": name,
                        "current": str(current_version),
                        "latest": str(latest),
                        "source": source,
                        "location": location,
                        "security": is_security,
                    },
                    created_at=utc_now(),
                )
            )
        return candidates

    def _read_requirements(self, workspace: Path) -> list[tuple[str, str | None, str, str]]:
        entries: list[tuple[str, str | None, str, str]] = []
        for path in sorted(workspace.glob("requirements*.txt")):
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for index, line in enumerate(lines, 1):
                raw = line.strip()
                if not raw or raw.startswith(("#", "-", "git+", "http")):
                    continue
                try:
                    requirement = Requirement(raw.split(";")[0].strip())
                except InvalidRequirement:
                    continue
                if requirement.url:
                    continue
                current = self._pinned_version(requirement)
                entries.append(
                    (
                        requirement.name,
                        current,
                        str(path.relative_to(workspace)),
                        f"line {index}",
                    )
                )
        return entries

    def _read_pyproject(self, workspace: Path) -> list[tuple[str, str | None, str, str]]:
        path = workspace / "pyproject.toml"
        if not path.exists():
            return []
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            return []
        dependencies = data.get("project", {}).get("dependencies", [])
        entries: list[tuple[str, str | None, str, str]] = []
        if isinstance(dependencies, list):
            for index, raw in enumerate(dependencies):
                if not isinstance(raw, str):
                    continue
                try:
                    requirement = Requirement(raw.split(";")[0].strip())
                except InvalidRequirement:
                    continue
                entries.append(
                    (
                        requirement.name,
                        self._pinned_version(requirement),
                        "pyproject.toml",
                        f"dependencies[{index}]",
                    )
                )
        return entries

    @staticmethod
    def _pinned_version(requirement: Requirement) -> str | None:
        for specifier in requirement.specifier:
            if specifier.operator in {"==", "==="}:
                return specifier.version
        return None

    @staticmethod
    def _candidate_version(
        payload: dict[str, Any], current: Version, is_security: bool
    ) -> Version | None:
        releases = payload.get("releases")
        versions: list[Version] = []
        if isinstance(releases, dict):
            for raw, files in releases.items():
                try:
                    version = Version(str(raw))
                except InvalidVersion:
                    continue
                if version.is_prerelease:
                    continue
                if (
                    isinstance(files, list)
                    and files
                    and all(isinstance(item, dict) and item.get("yanked") for item in files)
                ):
                    continue
                versions.append(version)
        if not versions:
            info = payload.get("info", {})
            latest_raw = info.get("version") if isinstance(info, dict) else None
            if not latest_raw:
                return None
            try:
                versions = [Version(str(latest_raw))]
            except InvalidVersion:
                return None
        if is_security:
            return max(versions)
        same_major = [version for version in versions if version.major == current.major]
        return max(same_major) if same_major else None

    @staticmethod
    def _default_pip_audit(workspace: Path) -> set[str]:
        requirements = workspace / "requirements.txt"
        if not requirements.exists():
            return set()
        try:
            completed = subprocess.run(
                ["pip-audit", "-r", str(requirements), "--format", "json"],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
            if completed.returncode not in {0, 1}:
                return set()
            payload = json.loads(completed.stdout or "[]")
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
            return set()
        vulnerable: set[str] = set()
        if isinstance(payload, list):
            for item in payload:
                if isinstance(item, dict):
                    name = item.get("name")
                    if isinstance(name, str):
                        vulnerable.add(name.lower())
        return vulnerable

    @staticmethod
    def _tail(value: str) -> str:
        return _tail(value)
