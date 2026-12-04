from __future__ import annotations

import concurrent.futures
import contextlib
import os
import time
from pathlib import Path
from typing import Any

from scm_agent.domain.errors import (
    SandboxError,
    SandboxTimeoutError,
    SandboxUnavailableError,
)
from scm_agent.domain.models import CheckResult, CheckSpec, CommandResult


class DockerSandboxRunner:
    """Runs untrusted repository commands in a hardened, short-lived container."""

    def __init__(
        self,
        *,
        image: str,
        cpus: float = 2.0,
        memory_mb: int = 2048,
        pids: int = 512,
        timeout: int = 600,
        client: Any | None = None,
    ) -> None:
        self.image = image
        self.cpus = cpus
        self.memory_mb = memory_mb
        self.pids = pids
        self.timeout = timeout
        self._client = client
        self._containers: list[Any] = []

    @property
    def client(self) -> Any:
        if self._client is None:
            try:
                import docker
            except Exception as exc:  # pragma: no cover - dependency installed
                raise SandboxUnavailableError(f"Docker SDK unavailable: {exc}") from exc
            try:
                self._client = docker.from_env()  # type: ignore[attr-defined]
                self._client.ping()
            except Exception as exc:
                raise SandboxUnavailableError(f"Docker is unavailable: {exc}") from exc
        return self._client

    def check_available(self) -> None:
        try:
            self.client.images.get(self.image)
        except Exception as exc:
            raise SandboxUnavailableError(
                f"Sandbox image {self.image!r} is unavailable: {exc}"
            ) from exc

    def prepare(
        self, workspace: Path, commands: list[list[str]], *, timeout: int | None = None
    ) -> list[CommandResult]:
        return self._run_phase(workspace, commands, network="bridge", timeout=timeout)

    def verify(
        self, workspace: Path, commands: list[CheckSpec], *, timeout: int | None = None
    ) -> list[CheckResult]:
        results: list[CheckResult] = []
        raw = self._run_phase(
            workspace,
            [spec.command for spec in commands],
            network="none",
            timeout=timeout,
        )
        for spec, result in zip(commands, raw, strict=True):
            results.append(CheckResult(spec=spec, result=result))
        return results

    def cleanup(self) -> None:
        for container in self._containers:
            with contextlib.suppress(Exception):
                container.stop(timeout=1)
            with contextlib.suppress(Exception):
                container.remove(force=True)
        self._containers.clear()

    def _run_phase(
        self,
        workspace: Path,
        commands: list[list[str]],
        *,
        network: str,
        timeout: int | None,
    ) -> list[CommandResult]:
        self.check_available()
        container = self._create_container(workspace, network=network)
        results: list[CommandResult] = []
        try:
            for command in commands:
                results.append(self._exec(container, command, timeout=timeout or self.timeout))
        finally:
            self.cleanup()
        return results

    def _create_container(self, workspace: Path, *, network: str) -> Any:
        if not workspace.is_dir():
            raise SandboxError(f"Workspace does not exist: {workspace}")
        try:
            container = self.client.containers.create(
                self.image,
                command=["sleep", "infinity"],
                detach=True,
                working_dir="/workspace",
                volumes={str(workspace.resolve()): {"bind": "/workspace", "mode": "rw"}},
                network=network,
                read_only=True,
                tmpfs={"/tmp": "rw,size=512m"},
                user=f"{os.getuid()}:{os.getgid()}",
                cap_drop=["ALL"],
                security_opt=["no-new-privileges"],
                mem_limit=f"{self.memory_mb}m",
                nano_cpus=int(self.cpus * 1_000_000_000),
                pids_limit=self.pids,
                environment={
                    "HOME": "/tmp/home",
                    "PATH": "/workspace/.sandbox-venv/bin:/usr/local/bin:/usr/bin:/bin",
                    "VIRTUAL_ENV": "/workspace/.sandbox-venv",
                    "UV_PROJECT_ENVIRONMENT": "/workspace/.sandbox-venv",
                    "POETRY_VIRTUALENVS_CREATE": "false",
                    "POETRY_CACHE_DIR": "/tmp/poetry-cache",
                    "PYTHONHASHSEED": "0",
                    "TZ": "UTC",
                    "CI": "true",
                    "UV_CACHE_DIR": "/tmp/uv-cache",
                    "UV_PYTHON_INSTALL_DIR": "/tmp/uv-python",
                    "XDG_CONFIG_HOME": "/tmp/config",
                    "XDG_DATA_HOME": "/tmp/data",
                    "XDG_CACHE_HOME": "/tmp/cache",
                    "PIP_CACHE_DIR": "/tmp/pip-cache",
                },
            )
            container.start()
            self._containers.append(container)
            return container
        except Exception as exc:
            raise SandboxError(f"Failed to start sandbox: {exc}") from exc

    def _exec(self, container: Any, command: list[str], *, timeout: int) -> CommandResult:
        started = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(container.exec_run, command, workdir="/workspace", demux=True)
            try:
                result = future.result(timeout=timeout)
            except concurrent.futures.TimeoutError:
                with contextlib.suppress(Exception):
                    container.kill()
                return CommandResult(
                    command=" ".join(command),
                    exit_code=124,
                    stderr=f"command timed out after {timeout}s",
                    duration_seconds=time.monotonic() - started,
                    timed_out=True,
                )
            except Exception as exc:
                raise SandboxError(f"Sandbox command failed: {exc}") from exc
        stdout, stderr = result.output if isinstance(result.output, tuple) else (result.output, b"")
        duration = time.monotonic() - started
        if duration > timeout:
            raise SandboxTimeoutError(f"Command exceeded timeout: {' '.join(command)}")
        return CommandResult(
            command=" ".join(command),
            exit_code=int(result.exit_code),
            stdout=(stdout or b"").decode("utf-8", errors="replace")[-20_000:],
            stderr=(stderr or b"").decode("utf-8", errors="replace")[-20_000:],
            duration_seconds=duration,
        )
