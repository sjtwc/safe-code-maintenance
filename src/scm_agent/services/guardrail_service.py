from __future__ import annotations

import uuid
from pathlib import Path

from scm_agent.adapters.persistence.dependency_store import DependencyStore
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.secrets.scanner import DetectSecretsScanner
from scm_agent.config import Settings
from scm_agent.domain.enums import CandidateKind, GuardrailStatus
from scm_agent.domain.models import GuardrailPolicy, utc_now
from scm_agent.policies.guardrails import LOCKFILE_NAMES, GuardrailEvaluator, GuardrailResult


class GuardrailService:
    def __init__(
        self,
        store: SqliteStore,
        settings: Settings,
        *,
        evaluator: GuardrailEvaluator | None = None,
        scanner: DetectSecretsScanner | None = None,
        dependency_store: DependencyStore | None = None,
    ) -> None:
        self._store = store
        self._settings = settings
        self._evaluator = evaluator or GuardrailEvaluator()
        self._scanner = scanner or DetectSecretsScanner()
        self._dependencies = dependency_store

    def evaluate(
        self,
        *,
        run_id: str,
        kind: CandidateKind,
        workspace: Path,
        changed_files: list[str],
        lines_added: int,
        lines_removed: int,
    ) -> GuardrailResult:
        existing = self._store.get_guardrail_snapshot(run_id)
        policy = existing or GuardrailPolicy(
            id=str(uuid.uuid4()),
            run_id=run_id,
            max_files=self._settings.max_files_changed,
            max_lines=self._settings.max_lines_changed,
            max_lockfile_packages=self._settings.max_lockfile_packages,
            max_lockfile_lines=self._settings.max_lockfile_lines,
            max_lockfile_size_mb=self._settings.max_lockfile_size_mb,
            allowed_kinds=list(self._settings.allowed_change_kinds),
            protected_paths=list(self._settings.protected_paths),
            secret_scan_status=GuardrailStatus.PASSED,
            created_at=utc_now(),
        )

        lockfile_packages = 0
        lockfile_lines = 0
        lockfile_size_mb = 0
        lockfile_paths = [
            path for path in changed_files if path.rsplit("/", 1)[-1] in LOCKFILE_NAMES
        ]
        if lockfile_paths:
            lockfile_lines = lines_added + lines_removed
            if self._dependencies is not None:
                snapshot = self._dependencies.get_snapshot(run_id)
                if snapshot is not None:
                    lockfile_packages = len(self._dependencies.list_changes(snapshot.id))
            for relative in lockfile_paths:
                candidate_path = workspace / relative
                if candidate_path.exists():
                    size_bytes = candidate_path.stat().st_size
                    lockfile_size_mb = max(
                        lockfile_size_mb, (size_bytes + 1024 * 1024 - 1) // (1024 * 1024)
                    )

        result = self._evaluator.evaluate(
            policy=policy,
            kind=kind,
            changed_files=changed_files,
            lines_added=lines_added,
            lines_removed=lines_removed,
            lockfile_packages=lockfile_packages,
            lockfile_lines=lockfile_lines,
            lockfile_size_mb=lockfile_size_mb,
        )
        findings = self._scanner.scan(workspace, changed_files)
        secret_status = GuardrailStatus.PASSED
        if findings:
            secret_status = GuardrailStatus.BLOCKED
            result = GuardrailResult(
                passed=False,
                violations=[
                    *result.violations,
                    "secret scan findings: " + ", ".join(findings),
                ],
                protected_paths=result.protected_paths,
            )
        if existing is None:
            self._store.add_guardrail_snapshot(
                policy.model_copy(update={"secret_scan_status": secret_status})
            )
        return result
