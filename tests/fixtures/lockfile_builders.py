from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from scm_agent.domain.models import CommandResult


def write_uv_workspace(
    root: Path,
    *,
    package: str = "requests",
    current: str = "2.31.0",
    constraint: str | None = None,
    dependencies: dict[str, str] | None = None,
    extra_packages: dict[str, str] | None = None,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    direct = dependencies or {"urllib3": "2.0.7"}
    constraint = constraint if constraint is not None else f"=={current}"
    (root / "pyproject.toml").write_text(
        "\n".join(
            [
                "[project]",
                'name = "uv-fixture"',
                'version = "0.1.0"',
                'requires-python = ">=3.12"',
                f'dependencies = ["{package}{constraint}"]',
                "",
            ]
        ),
        encoding="utf-8",
    )
    packages = [
        f'[[package]]\nname = "{package}"\nversion = "{current}"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
        "dependencies = [\n" + "".join(f'    {{ name = "{name}" }},\n' for name in direct) + "]\n"
        f'sdist = {{ url = "https://example.invalid/{package}", hash = "sha256:aaa", size = 1 }}\n'
    ]
    for name, version in direct.items():
        packages.append(
            f'[[package]]\nname = "{name}"\nversion = "{version}"\n'
            'source = { registry = "https://pypi.org/simple" }\n'
            f'sdist = {{ url = "https://example.invalid/{name}", hash = "sha256:{name}", size = 1 }}\n'
        )
    for name, version in (extra_packages or {}).items():
        packages.append(
            f'[[package]]\nname = "{name}"\nversion = "{version}"\n'
            'source = { registry = "https://pypi.org/simple" }\n'
            f'sdist = {{ url = "https://example.invalid/{name}", hash = "sha256:{name}", size = 1 }}\n'
        )
    (root / "uv.lock").write_text(
        'version = 1\nrevision = 1\nrequires-python = ">=3.12"\n\n' + "\n".join(packages),
        encoding="utf-8",
    )
    return root


def write_poetry_workspace(
    root: Path,
    *,
    package: str = "requests",
    current: str = "2.31.0",
    constraint: str | None = None,
    dependencies: dict[str, str] | None = None,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    direct = dependencies or {"urllib3": ">=1.21.1,<3"}
    constraint = constraint if constraint is not None else current
    (root / "pyproject.toml").write_text(
        "\n".join(
            [
                "[tool.poetry]",
                'name = "poetry-fixture"',
                'version = "0.1.0"',
                'description = ""',
                'authors = ["Test <test@example.com>"]',
                "",
                "[tool.poetry.dependencies]",
                'python = "^3.12"',
                f'{package} = "{constraint}"',
                "",
                "[build-system]",
                'requires = ["poetry-core"]',
                'build-backend = "poetry.core.masonry.api"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    packages = [
        f'[[package]]\nname = "{package}"\nversion = "{current}"\n'
        'description = ""\noptional = false\npython-versions = ">=3.8"\nfiles = []\n'
        "[package.dependencies]\n"
        + "".join(f'{name} = "{spec}"\n' for name, spec in direct.items())
        + "\n"
    ]
    for name in direct:
        packages.append(
            f'[[package]]\nname = "{name}"\nversion = "2.0.7"\n'
            'description = ""\noptional = false\npython-versions = ">=3.8"\nfiles = []\n\n'
        )
    packages.append(
        '[metadata]\nlock-version = "2.0"\npython-versions = "^3.12"\ncontent-hash = "abc"\n'
    )
    (root / "poetry.lock").write_text("\n".join(packages), encoding="utf-8")
    return root


def pypi_payload(
    versions: list[str],
    *,
    yanked: set[str] | None = None,
) -> dict[str, Any]:
    yanked = yanked or set()
    releases: dict[str, list[dict[str, Any]]] = {}
    for version in versions:
        releases[version] = [{"yanked": version in yanked}]
    return {"info": {"version": versions[-1]}, "releases": releases}


class FakeCommandRunner:
    """Deterministic command runner used by unit tests."""

    def __init__(
        self,
        *,
        version_output: str = "uv 0.9.0",
        consistency_ok: bool = True,
        regenerate: dict[str, str] | None = None,
        rewrite: bool = False,
        extra_package: tuple[str, str] | None = None,
    ) -> None:
        self.version_output = version_output
        self.consistency_ok = consistency_ok
        self.regenerate = regenerate or {}
        self.rewrite = rewrite
        self.extra_package = extra_package
        self.calls: list[list[str]] = []

    def __call__(self, workspace: Path, command: list[str], timeout: int) -> CommandResult:
        self.calls.append(command)
        printable = " ".join(command)
        if "--version" in command:
            return CommandResult(command=printable, exit_code=0, stdout=self.version_output)
        if command[-1] in {"--check", "--lock"}:
            return CommandResult(
                command=printable,
                exit_code=0 if self.consistency_ok else 1,
                stderr="" if self.consistency_ok else "lock out of date",
            )
        if self.rewrite and "pyproject.toml" not in " ".join(command):
            self._rewrite_lockfile(workspace)
        return CommandResult(command=printable, exit_code=0)

    def _rewrite_lockfile(self, workspace: Path) -> None:
        lock = workspace / "uv.lock"
        if not lock.exists():
            return
        text = lock.read_text(encoding="utf-8")
        for package, version in self.regenerate.items():
            text = re.sub(
                rf'(name = "{re.escape(package)}"\nversion = ")[^"]+(")',
                rf"\g<1>{version}\g<2>",
                text,
            )
        if self.extra_package:
            name, version = self.extra_package
            text += (
                f'\n[[package]]\nname = "{name}"\nversion = "{version}"\n'
                'source = { registry = "https://pypi.org/simple" }\n'
            )
        lock.write_text(text, encoding="utf-8")


class FakeAuditRunner:
    def __init__(self, vulnerabilities: dict[str, list[str]] | None = None) -> None:
        self.vulnerabilities = vulnerabilities or {}

    def __call__(self, workspace: Path, command: list[str], timeout: int) -> CommandResult:
        payload = [
            {"name": name, "vulns": [{"id": advisory}]}
            for name, advisories in self.vulnerabilities.items()
            for advisory in advisories
        ]
        return CommandResult(command=" ".join(command), exit_code=1, stdout=json.dumps(payload))
