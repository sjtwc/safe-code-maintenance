"""Domain models for dry-run analysis reports and delivery previews."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator

from scm_agent.domain.enums import DryRunOutcome, RunMode


class DeliveryPreview(BaseModel):
    """The delivery that would have happened, without creating any remote state."""

    title: str
    body: str
    branch_name: str
    base_branch: str
    is_preview: bool = True


class DryRunReport(BaseModel):
    """Persisted analysis-only evidence for one dry-run."""

    id: str
    run_id: str
    mode: RunMode = RunMode.DRY_RUN
    outcome: DryRunOutcome
    duration_seconds: int = Field(ge=0)
    delivery_preview: DeliveryPreview
    report: dict[str, Any]
    created_at: str

    @model_validator(mode="after")
    def _validate_mode(self) -> DryRunReport:
        if self.mode is not RunMode.DRY_RUN:
            raise ValueError("a dry-run report requires mode=dry_run")
        return self
