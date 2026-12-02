from __future__ import annotations

import uuid
from pathlib import Path

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.secrets.scanner import DetectSecretsScanner
from scm_agent.config import Settings
from scm_agent.domain.enums import CandidateKind, GuardrailStatus
from scm_agent.domain.models import GuardrailPolicy, utc_now
from scm_agent.policies.guardrails import GuardrailEvaluator, GuardrailResult


class GuardrailService:
    def __init__(
        self,
        store: SqliteStore,
        settings: Settings,
        *,
        evaluator: GuardrailEvaluator | None = None,
        scanner: DetectSecretsScanner | None = None,
    ) -> None:
        self._store = store
        self._settings = settings
        self._evaluator = evaluator or GuardrailEvaluator()
        self._scanner = scanner or DetectSecretsScanner()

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
            allowed_kinds=list(self._settings.allowed_change_kinds),
            protected_paths=list(self._settings.protected_paths),
            secret_scan_status=GuardrailStatus.PASSED,
            created_at=utc_now(),
        )
        result = self._evaluator.evaluate(
            policy=policy,
            kind=kind,
            changed_files=changed_files,
            lines_added=lines_added,
            lines_removed=lines_removed,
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
