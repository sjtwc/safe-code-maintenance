from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from scm_agent.adapters.sandbox.docker_runner import DockerSandboxRunner
from scm_agent.domain.errors import SandboxError, SandboxUnavailableError
from scm_agent.domain.models import CheckSpec


class FakeContainer:
    def __init__(self, *, output: tuple[bytes, bytes] = (b"ok", b""), exit_code: int = 0) -> None:
        self.output = output
        self.exit_code = exit_code
        self.started = False
        self.stopped = False
        self.removed = False
        self.killed = False
        self.commands: list[list[str]] = []

    def start(self) -> None:
        self.started = True

    def exec_run(
        self, command: list[str], workdir: str | None = None, demux: bool = True
    ) -> object:
        self.commands.append(command)
        return SimpleNamespace(output=self.output, exit_code=self.exit_code)

    def stop(self, timeout: int = 1) -> None:
        self.stopped = True

    def remove(self, force: bool = True) -> None:
        self.removed = True

    def kill(self) -> None:
        self.killed = True


class FakeImages:
    def __init__(self, available: bool = True) -> None:
        self.available = available

    def get(self, image: str) -> object:
        if not self.available:
            raise RuntimeError("missing image")
        return object()


class FakeContainers:
    def __init__(self, container: FakeContainer) -> None:
        self.container = container
        self.kwargs: dict[str, object] = {}

    def create(self, *args: object, **kwargs: object) -> FakeContainer:
        self.kwargs = kwargs
        return self.container


class FakeDockerClient:
    def __init__(self, available: bool = True, exit_code: int = 0) -> None:
        self.images = FakeImages(available)
        self.container = FakeContainer(exit_code=exit_code)
        self.containers = FakeContainers(self.container)

    def ping(self) -> None:
        return None


def test_prepare_and_verify_use_expected_networks(tmp_path: Path) -> None:
    client = FakeDockerClient()
    runner = DockerSandboxRunner(image="image", client=client)
    prepare = runner.prepare(tmp_path, [["echo", "ok"]])
    assert prepare[0].ok
    assert client.containers.kwargs["network"] == "bridge"
    verify = runner.verify(tmp_path, [CheckSpec(name="true", command=["true"])])
    assert verify[0].result.ok
    assert client.containers.kwargs["network"] == "none"
    assert client.container.removed is True


def test_missing_image_raises(tmp_path: Path) -> None:
    client = FakeDockerClient(available=False)
    runner = DockerSandboxRunner(image="image", client=client)
    with pytest.raises(SandboxUnavailableError):
        runner.check_available()


def test_missing_workspace_raises(tmp_path: Path) -> None:
    client = FakeDockerClient()
    runner = DockerSandboxRunner(image="image", client=client)
    with pytest.raises(SandboxError):
        runner.prepare(tmp_path / "does-not-exist", [["true"]])
