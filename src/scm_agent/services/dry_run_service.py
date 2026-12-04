"""Build dry-run analysis reports and delivery previews."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from scm_agent.domain.dry_run import DeliveryPreview, DryRunReport
from scm_agent.domain.enums import DryRunOutcome, RunMode
from scm_agent.domain.models import (
    CandidateChange,
    GuardrailPolicy,
    MaintenanceRun,
    ProposedChangeSet,
    RepositoryConnection,
    ValidationResult,
    utc_now,
)
from scm_agent.domain.redaction import redact


class DryRunService:
    """Renders the shared delivery body and persists analysis-only evidence."""

    def render_body(
        self,
        *,
        run: MaintenanceRun,
        repo: RepositoryConnection,
        candidate: CandidateChange | None,
        change_set: ProposedChangeSet | None,
        validations: list[ValidationResult],
        guardrails: GuardrailPolicy | None,
        mode: RunMode,
    ) -> str:
        dry_run = mode is RunMode.DRY_RUN
        lines: list[str] = []
        if dry_run:
            lines.extend(
                [
                    "> **DRY RUN — analysis only. No Draft PR was created and no remote",
                    "> branch, commit, push, or fork exists.**",
                    "",
                ]
            )
        if candidate is None:
            lines.extend(
                [
                    "## Summary",
                    "No deliverable change was produced.",
                    "",
                    "## Human action required",
                    (
                        "Review the reasons above. Start a real run only after the "
                        "repository is ready."
                    ),
                ]
            )
            return "\n".join(lines)

        evidence = candidate.evidence
        files: list[str] = []
        if change_set is not None:
            files = [
                line.removeprefix("+++ b/")
                for line in change_set.diff_summary.splitlines()
                if line.startswith("+++ b/")
            ]
        validation_lines = [
            f"- {validation.phase.value} attempt {validation.attempt}: {validation.status.value}"
            for validation in validations
        ]
        dependency_lines: list[str] = []
        if evidence.get("strategy") == "lockfile":
            chain = [str(item) for item in evidence.get("chain", [])]
            advisories = [str(item) for item in evidence.get("advisories", [])]
            dependency_lines = [
                "",
                "## Dependency chain",
                " -> ".join(chain) if chain else "direct dependency",
                "",
                "## Dependency evidence",
                f"- Manager: {evidence.get('manager')}",
                f"- Direct: {evidence.get('direct')}",
                f"- Old version: {evidence.get('current')}",
                f"- New version: {evidence.get('latest')}",
                f"- Constraint change: "
                f"{evidence.get('constraint') if evidence.get('constraint_change_required') else 'none'}",
                f"- Reason: {evidence.get('reason')}",
                f"- Advisories: {', '.join(advisories) if advisories else 'none recorded'}",
                f"- Lockfile: `{evidence.get('lockfile')}`",
            ]

        lines.extend(
            [
                "## Summary",
                candidate.summary,
                "",
                "## Why this change",
                candidate.rationale,
                "",
                "## Risk",
                candidate.risk.value,
                *dependency_lines,
                "",
                "## Changed files",
                *([f"- `{path}`" for path in files] or ["- no files changed"]),
                "",
                "## Validation",
                *(validation_lines or ["- No validation recorded"]),
                "",
                "## Guardrails",
                (
                    f"- Scope: {change_set.files_changed} files, "
                    f"{change_set.lines_added + change_set.lines_removed} lines"
                    if change_set is not None
                    else "- Scope: not recorded"
                ),
                f"- Secret scan: {guardrails.secret_scan_status.value if guardrails else 'not recorded'}",
                f"- Protected paths: {', '.join(guardrails.protected_paths) if guardrails else 'none'}",
                "",
                "## Run",
                f"- Run ID: `{run.id}`",
                f"- Repository: `{repo.owner}/{repo.name}`",
                f"- Mode: {'dry-run' if dry_run else 'real'}",
                "",
                "## Human action required",
                (
                    "This is a dry-run preview. No PR exists. A human must start a real "
                    "run to deliver the change."
                    if dry_run
                    else (
                        "This Draft PR was created by an automated maintenance agent. "
                        "The agent will not merge, enable auto-merge, mark it ready for "
                        "review, or modify the upstream default branch. A human must "
                        "review and merge."
                    )
                ),
            ]
        )
        return "\n".join(lines)

    def build_preview(
        self,
        *,
        run: MaintenanceRun,
        repo: RepositoryConnection,
        candidate: CandidateChange | None,
        change_set: ProposedChangeSet | None,
        validations: list[ValidationResult],
        guardrails: GuardrailPolicy | None,
        mode: RunMode,
    ) -> DeliveryPreview:
        title = self._commit_message(candidate)
        branch = (
            change_set.branch_name if change_set is not None else f"agent/{run.id[:8]}-maintenance"
        )
        return DeliveryPreview(
            title=title,
            body=self.render_body(
                run=run,
                repo=repo,
                candidate=candidate,
                change_set=change_set,
                validations=validations,
                guardrails=guardrails,
                mode=mode,
            ),
            branch_name=branch,
            base_branch=run.base_branch,
        )

    def build_report(
        self,
        *,
        run: MaintenanceRun,
        repo: RepositoryConnection,
        candidate: CandidateChange | None,
        change_set: ProposedChangeSet | None,
        validations: list[ValidationResult],
        guardrails: GuardrailPolicy | None,
        outcome: DryRunOutcome,
        reason: str,
        diff_text: str,
        now: str | None = None,
    ) -> DryRunReport:
        created_at = now or utc_now()
        preview = self.build_preview(
            run=run,
            repo=repo,
            candidate=candidate,
            change_set=change_set,
            validations=validations,
            guardrails=guardrails,
            mode=RunMode.DRY_RUN,
        )
        report: dict[str, Any] = {
            "run_id": run.id,
            "repository": f"{repo.owner}/{repo.name}",
            "mode": RunMode.DRY_RUN.value,
            "outcome": outcome.value,
            "reason": reason,
            "duration_seconds": self._duration_seconds(run, created_at),
            "candidate": candidate.model_dump(mode="json") if candidate else None,
            "change_set": change_set.model_dump(mode="json") if change_set else None,
            "validations": [item.model_dump(mode="json") for item in validations],
            "guardrails": guardrails.model_dump(mode="json") if guardrails else None,
            "proposed_diff": redact(diff_text)[:20_000],
            "delivery": None,
            "remote_side_effects": False,
        }
        return DryRunReport(
            id=str(uuid.uuid4()),
            run_id=run.id,
            mode=RunMode.DRY_RUN,
            outcome=outcome,
            duration_seconds=self._duration_seconds(run, created_at),
            delivery_preview=preview,
            report=report,
            created_at=created_at,
        )

    @staticmethod
    def _duration_seconds(run: MaintenanceRun, now: str) -> int:
        started = run.started_at or run.created_at
        try:
            start = datetime.fromisoformat(started.replace("Z", "+00:00"))
            end = datetime.fromisoformat(now.replace("Z", "+00:00"))
        except ValueError:
            return 0
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        if end.tzinfo is None:
            end = end.replace(tzinfo=UTC)
        return max(0, int((end - start).total_seconds()))

    @staticmethod
    def _commit_message(candidate: CandidateChange | None) -> str:
        if candidate is None:
            return "chore: no eligible maintenance change"
        if candidate.kind.value == "dependency_upgrade":
            package = str(candidate.evidence.get("package", "dependency"))
            latest = str(candidate.evidence.get("latest", ""))
            message = f"fix(deps): bump {package} to {latest}"
        else:
            message = f"fix: address failing check {candidate.target}"
        return message[:72]
