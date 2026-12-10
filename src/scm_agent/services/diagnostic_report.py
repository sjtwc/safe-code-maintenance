"""Rendering and persistence helpers for onboarding diagnostics."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from scm_agent.domain.diagnostics import (
    DiagnosticCheck,
    FleetDiagnosticSummary,
    RepositoryDiagnostic,
)
from scm_agent.domain.enums import DiagnosticCheckStatus, DiagnosticStatus
from scm_agent.domain.redaction import redact


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _redact_value(item) for key, item in value.items()}
    return value


def redact_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return cast(dict[str, Any], _redact_value(payload))


def repository_payload(report: RepositoryDiagnostic) -> dict[str, Any]:
    payload = report.model_dump(mode="json")
    payload["overall_status"] = report.status.value
    payload["next_actions"] = report.next_actions
    return redact_payload(payload)


def fleet_payload(summary: FleetDiagnosticSummary) -> dict[str, Any]:
    payload = summary.model_dump(mode="json")
    payload["scope"] = "group"
    payload["overall_status"] = summary.status.value
    payload["counts"] = summary.counts
    payload["reports"] = [repository_payload(item) for item in summary.reports]
    return redact_payload(payload)


def _render_check(check: DiagnosticCheck) -> list[str]:
    label = check.status.value.upper()
    lines = [f"{label:<4} {check.id:<18} {check.reason}"]
    if check.remediation:
        lines.append(f"      Fix: {check.remediation}")
    return lines


def render_repository(report: RepositoryDiagnostic) -> str:
    lines = [
        f"Onboarding diagnostic: {report.owner}/{report.name}",
        f"Overall: {report.status.value.upper()}",
        f"Started: {report.started_at}",
        f"Duration: {report.duration_seconds}s",
        "",
    ]
    for check in report.checks:
        lines.extend(_render_check(check))
    actions = report.next_actions
    lines.extend(["", "Next actions:"])
    if actions:
        lines.extend(f"{index}. {action}" for index, action in enumerate(actions, 1))
    else:
        lines.append("- None")
    lines.extend(["", report.caveat])
    return "\n".join(lines) + "\n"


def render_fleet(summary: FleetDiagnosticSummary) -> str:
    counts = summary.counts
    lines = [
        f"Fleet diagnostic: {summary.group_name}",
        f"Overall: {summary.status.value.upper()}",
        f"Repositories: {counts['total']}",
        (
            f"Ready: {counts['ready']}  Warnings: {counts['ready_with_warnings']}  "
            f"Blocked: {counts['blocked']}  Unavailable: {counts['unavailable']}"
        ),
        "",
    ]
    for report in summary.reports:
        status = report.status.value.upper()
        blocking = next(
            (check for check in report.checks if check.status is DiagnosticCheckStatus.FAIL),
            None,
        )
        warning = next(
            (check for check in report.checks if check.status is DiagnosticCheckStatus.WARN),
            None,
        )
        selected = blocking or warning
        reason = selected.reason if selected else "all checks passed"
        lines.append(f"{status:<10} {report.owner}/{report.name}  {reason}")
    lines.extend(["", summary.caveat])
    return "\n".join(lines) + "\n"


def write_saved_report(
    artifact_dir: Path,
    diagnostic_id: str,
    *,
    markdown: str,
    payload: dict[str, Any],
) -> Path:
    target = artifact_dir / "diagnostics" / diagnostic_id
    target.mkdir(parents=True, exist_ok=True)
    (target / "diagnostic-report.md").write_text(markdown, encoding="utf-8")
    (target / "diagnostic-report.json").write_text(
        json.dumps(redact_payload(payload), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return target


def overall_for_reports(reports: list[RepositoryDiagnostic]) -> DiagnosticStatus:
    if not reports:
        return DiagnosticStatus.UNAVAILABLE
    statuses = {report.status for report in reports}
    if DiagnosticStatus.BLOCKED in statuses:
        return DiagnosticStatus.BLOCKED
    if statuses == {DiagnosticStatus.UNAVAILABLE}:
        return DiagnosticStatus.UNAVAILABLE
    if DiagnosticStatus.READY_WITH_WARNINGS in statuses or DiagnosticStatus.UNAVAILABLE in statuses:
        return DiagnosticStatus.READY_WITH_WARNINGS
    return DiagnosticStatus.READY
