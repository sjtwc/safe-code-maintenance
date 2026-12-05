from __future__ import annotations

import json
from typing import Any

from scm_agent.adapters.persistence.dependency_store import DependencyStore
from scm_agent.adapters.persistence.dry_run_store import DryRunStore
from scm_agent.adapters.persistence.repositories import SqliteStore


class ReportService:
    def __init__(
        self,
        store: SqliteStore,
        dependency_store: DependencyStore | None = None,
        dry_run_store: DryRunStore | None = None,
    ) -> None:
        self._store = store
        self._dependencies = dependency_store
        self._dry_runs = dry_run_store

    def build(self, run_id: str) -> dict[str, Any]:
        run = self._store.get_run(run_id)
        if run is None:
            return {}
        repo = self._store.get_repository(run.repository_id)
        snapshot = self._dependencies.get_snapshot(run_id) if self._dependencies else None
        changes = (
            self._dependencies.list_changes(snapshot.id) if self._dependencies and snapshot else []
        )
        dry_run_report = self._dry_runs.get_report(run_id) if self._dry_runs else None
        return {
            "run": run.model_dump(mode="json"),
            "repository": repo.model_dump(mode="json") if repo else None,
            "dry_run_report": (dry_run_report.model_dump(mode="json") if dry_run_report else None),
            "dependency_snapshot": (snapshot.model_dump(mode="json") if snapshot else None),
            "dependency_changes": [change.model_dump(mode="json") for change in changes],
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
        dry_run = run.get("mode") == "dry_run"
        heading = (
            f"# Dry-Run Analysis: {run.get('id', 'unknown')}"
            if dry_run
            else f"# Run {run.get('id', 'unknown')}"
        )
        lines = [
            heading,
            "",
            f"- Repository: {repo.get('owner', '')}/{repo.get('name', '')}",
            f"- Mode: {'dry-run' if dry_run else 'real'}",
            f"- Status: {run.get('status', '')}",
            f"- Outcome: {run.get('outcome') or 'pending'}",
            f"- Analysis outcome: {run.get('analysis_outcome') or 'n/a'}",
            f"- Branch: {run.get('branch_name') or 'n/a'}",
            f"- Draft PR: {(pr.get('url') if not dry_run else None) or 'not created'}",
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
        snapshot = report.get("dependency_snapshot")
        changes = report.get("dependency_changes") or []
        if snapshot:
            lines.extend(
                [
                    "",
                    "## Dependency evidence",
                    f"- Manager: {snapshot.get('manager')}",
                    f"- Tool version: {snapshot.get('tool_version')}",
                    f"- Lockfile format: {snapshot.get('lockfile_format_version')}",
                    f"- Packages: {snapshot.get('package_count')}",
                ]
            )
            if changes:
                lines.append("- Changes:")
                for change in changes:
                    chain = " -> ".join(change.get("chain") or [])
                    lines.append(
                        f"  - {change.get('package')} {change.get('old_version') or 'new'}"
                        f" -> {change.get('new_version') or 'removed'} "
                        f"[{change.get('churn_class')}]" + (f" chain={chain}" if chain else "")
                    )
        dry_report = report.get("dry_run_report")
        if dry_report:
            preview = dry_report.get("delivery_preview") or {}
            lines.extend(
                [
                    "",
                    "## Delivery preview",
                    f"- Title: {preview.get('title')}",
                    f"- Proposed branch: {preview.get('branch_name')}",
                    f"- Base branch: {preview.get('base_branch')}",
                    f"- Outcome: {dry_report.get('outcome')}",
                    f"- Duration: {dry_report.get('duration_seconds')}s",
                    "- No Draft PR was created; this is a preview only.",
                ]
            )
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
