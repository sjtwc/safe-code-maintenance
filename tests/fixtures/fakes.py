from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

from scm_agent.adapters.github.fake import FakeRepositoryHost
from scm_agent.domain.enums import CandidateKind, RiskLevel
from scm_agent.domain.models import (
    CandidateChange,
    CheckResult,
    CheckSpec,
    CommandResult,
    PatchProposal,
    utc_now,
)


class FakeSandboxRunner:
    def __init__(
        self,
        verify_sequences: list[list[bool]] | None = None,
        *,
        prepare_ok: bool = True,
    ) -> None:
        self.verify_sequences = verify_sequences or []
        self.prepare_ok = prepare_ok
        self.calls: list[tuple[str, object]] = []

    def prepare(
        self, workspace: Path, commands: list[list[str]], *, timeout: int | None = None
    ) -> list[CommandResult]:
        self.calls.append(("prepare", commands))
        return [
            CommandResult(
                command=" ".join(command),
                exit_code=0 if self.prepare_ok else 1,
                stderr="" if self.prepare_ok else "install failed",
            )
            for command in commands
        ]

    def verify(
        self, workspace: Path, commands: list[CheckSpec], *, timeout: int | None = None
    ) -> list[CheckResult]:
        self.calls.append(("verify", commands))
        sequence = self.verify_sequences.pop(0) if self.verify_sequences else []
        results: list[CheckResult] = []
        for index, spec in enumerate(commands):
            ok = sequence[index] if index < len(sequence) else True
            results.append(
                CheckResult(
                    spec=spec,
                    result=CommandResult(
                        command=" ".join(spec.command),
                        exit_code=0 if ok else 1,
                        stdout="ok" if ok else "",
                        stderr="" if ok else "deterministic failure",
                    ),
                )
            )
        return results

    def cleanup(self) -> None:
        self.calls.append(("cleanup", None))


class FakeModelClient:
    def __init__(self, files: dict[str, str] | None = None) -> None:
        self.files = files or {"src/example.py": "VALUE = 2\n"}
        self.calls: list[dict[str, str]] = []

    def propose_patch(
        self,
        *,
        candidate_kind: str,
        target: str,
        summary: str,
        failure_context: str,
        files_context: str,
    ) -> PatchProposal:
        self.calls.append(
            {
                "candidate_kind": candidate_kind,
                "target": target,
                "summary": summary,
            }
        )
        return PatchProposal(
            files=self.files,
            summary="Apply a minimal fix",
            rationale="Targets the failing check only.",
            risk=RiskLevel.LOW,
        )


class FakeDependencyAnalyzer:
    def __init__(self, candidate: CandidateChange | None = None) -> None:
        self.candidate = candidate

    def find_candidates(self, run_id: str, workspace: Path) -> list[CandidateChange]:
        if self.candidate is not None:
            return [self.candidate.model_copy(update={"run_id": run_id})]
        return [
            CandidateChange(
                id=str(uuid.uuid4()),
                run_id=run_id,
                kind=CandidateKind.DEPENDENCY_UPGRADE,
                target="demo==2.0.0",
                summary="Upgrade demo from 1.0.0 to 2.0.0",
                rationale="A newer release is available.",
                confidence=0.8,
                risk=RiskLevel.LOW,
                evidence={
                    "package": "demo",
                    "current": "1.0.0",
                    "latest": "2.0.0",
                    "source": "requirements.txt",
                    "location": "line 1",
                    "security": False,
                },
                created_at=utc_now(),
            )
        ]


class LocalRepositoryHost(FakeRepositoryHost):
    def __init__(self, clone_path: Path, fork_path: Path) -> None:
        super().__init__(repositories={"upstream/repo"})
        self.clone_path = str(clone_path)
        self.fork_path = str(fork_path)

    def clone_url(self, owner: str, name: str) -> str:
        return self.clone_path

    def fork_url(self, owner: str, name: str) -> str:
        return self.fork_path


def make_git_fixture(tmp_path: Path, requirements: str = "demo==1.0.0\n") -> tuple[Path, Path, str]:
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    (upstream / "requirements.txt").write_text(requirements, encoding="utf-8")
    (upstream / "tests").mkdir()
    (upstream / "tests" / "test_ok.py").write_text(
        "def test_ok():\n    assert True\n", encoding="utf-8"
    )
    subprocess.run(["git", "init", "-b", "main"], cwd=upstream, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=upstream,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=upstream,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "add", "."], cwd=upstream, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "chore: initial"],
        cwd=upstream,
        check=True,
        capture_output=True,
    )
    base_sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=upstream, check=True, capture_output=True, text=True
    ).stdout.strip()
    fork = tmp_path / "fork.git"
    subprocess.run(["git", "init", "--bare", str(fork)], check=True, capture_output=True)
    return upstream, fork, base_sha
