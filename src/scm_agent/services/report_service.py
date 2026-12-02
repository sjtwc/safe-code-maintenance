from __future__ import annotations

import json
from typing import Any

from scm_agent.adapters.persistence.repositories import SqliteStore


class ReportService:
    def __init__(self, store: SqliteStore) -> None:
        self._store = store

    def build(self, run_id: str) -> dict[str, Any]:
        run = self._store.get_run(run_id)
        if run is None:
            return {}
        repo = self._store.get_repository(run.repository_id)
        return {
            "run": run.model_dump(mode="json"),
            "repository": repo.model_dump(mode="json") if repo else None,
            "candidates": [
                candidate.model_dump(mode="json")
                for candidate in self._store.list_candidates(run_id)
            ],
            "change_set": (
                change.model_dump(mode="json")
                if (change := self._store.get_change_set(run_id))
                else None
            ),
            "validations": [
                validation.model_dump(mode="json")
                for validation in self._store.list_validations(run_id)
            ],
            "guardrails": (
                guardrail.model_dump(mode="json")
                if (guardrail := self._store.get_guardrail_snapshot(run_id))
                else None
            ),
            "pull_request": (
                pr.model_dump(mode="json")
                if (pr := self._store.get_pull_request_for_run(run_id))
                else None
            ),
            "decisions": [
                decision.model_dump(mode="json")
                for decision in self._store.list_human_decisions(run_id)
            ],
            "artifacts": self._store.list_artifacts(run_id),
            "audit": [
                event.model_dump(mode="json") for event in self._store.list_audit_events(run_id)
            ],
        }

    def render_markdown(self, report: dict[str, Any]) -> str:
        run = report.get("run") or {}
        repo = report.get("repository") or {}
        pr = report.get("pull_request") or {}
        lines = [
            f"# Run {run.get('id', 'unknown')}",
            "",
            f"- Repository: {repo.get('owner', '')}/{repo.get('name', '')}",
            f"- Status: {run.get('status', '')}",
            f"- Outcome: {run.get('outcome') or 'pending'}",
            f"- Branch: {run.get('branch_name') or 'n/a'}",
            f"- Draft PR: {pr.get('url') or 'not created'}",
            f"- Created: {run.get('created_at', '')}",
            f"- Finished: {run.get('finished_at') or 'pending'}",
            "",
            "## Candidates",
        ]
        for candidate in report.get("candidates", []):
            marker = "selected" if candidate.get("selected") else "rejected"
            lines.append(
                f"- [{marker}] {candidate.get('kind')}: {candidate.get('summary')} "
                f"(risk={candidate.get('risk')}, confidence={candidate.get('confidence')})"
            )
        if not report.get("candidates"):
            lines.append("- None")
        lines.extend(["", "## Validation"])
        for validation in report.get("validations", []):
            lines.append(
                f"- {validation.get('phase')} attempt {validation.get('attempt')}: "
                f"{validation.get('status')}"
            )
        if not report.get("validations"):
            lines.append("- None")
        lines.extend(["", "## Guardrails"])
        guardrails = report.get("guardrails")
        if guardrails:
            lines.append(f"- Secret scan: {guardrails.get('secret_scan_status')}")
            lines.append(
                f"- Limits: {guardrails.get('max_files')} files, "
                f"{guardrails.get('max_lines')} lines"
            )
        else:
            lines.append("- Not evaluated")
        lines.extend(["", "## Human decisions"])
        for decision in report.get("decisions", []):
            lines.append(
                f"- {decision.get('reviewer')} {decision.get('action')} "
                f"at {decision.get('decided_at')}"
            )
        if not report.get("decisions"):
            lines.append("- None")
        lines.extend(["", "## Audit events"])
        for event in report.get("audit", []):
            lines.append(f"- {event.get('seq')}. {event.get('action')}")
        return "\n".join(lines) + "\n"

    @staticmethod
    def to_json(report: dict[str, Any]) -> str:
        return json.dumps(report, indent=2, sort_keys=True)
