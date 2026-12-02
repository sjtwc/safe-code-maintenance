from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from scm_agent.domain.enums import RiskLevel
from scm_agent.domain.errors import ModelError
from scm_agent.domain.models import PatchProposal

_PROMPT_DIR = Path(__file__).resolve().parents[2] / "agent" / "prompts"


def load_prompt(name: str) -> str:
    path = _PROMPT_DIR / name
    return path.read_text(encoding="utf-8")


def _extract_json(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise ModelError(f"Model did not return JSON: {exc}") from exc
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError as nested:
            raise ModelError(f"Model returned invalid JSON: {nested}") from nested
    if not isinstance(parsed, dict):
        raise ModelError("Model response must be a JSON object")
    return parsed


class OpenAIModelClient:
    def __init__(
        self,
        *,
        model: str,
        api_key: str,
        base_url: str | None = None,
    ) -> None:
        try:
            from langchain_openai import ChatOpenAI
        except Exception as exc:  # pragma: no cover - dependency installed
            raise ModelError(f"langchain-openai unavailable: {exc}") from exc
        self._llm = ChatOpenAI(
            model=model,
            api_key=SecretStr(api_key),
            base_url=base_url,
            temperature=0,
        )

    def propose_patch(
        self,
        *,
        candidate_kind: str,
        target: str,
        summary: str,
        failure_context: str,
        files_context: str,
    ) -> PatchProposal:
        system = load_prompt("system.md")
        template = load_prompt(
            "bug_fix.md" if candidate_kind == "bug_fix" else "dependency_upgrade.md"
        )
        human = (
            template.replace("{{target}}", target)
            .replace("{{summary}}", summary)
            .replace("{{failure_context}}", failure_context[:20_000])
            .replace("{{files_context}}", files_context[:40_000])
        )
        try:
            from langchain_core.messages import HumanMessage, SystemMessage

            response = self._llm.invoke(
                [SystemMessage(content=system), HumanMessage(content=human)]
            )
            content = response.content
            if not isinstance(content, str):
                content = json.dumps(content)
        except Exception as exc:
            raise ModelError(f"Model call failed: {exc}") from exc
        payload = _extract_json(content)
        files = payload.get("files", {})
        if not isinstance(files, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in files.items()
        ):
            raise ModelError("Model returned an invalid files mapping")
        risk_raw = str(payload.get("risk", "low")).lower()
        risk = RiskLevel(risk_raw) if risk_raw in {"low", "medium", "high"} else RiskLevel.LOW
        return PatchProposal(
            files={str(k): str(v) for k, v in files.items()},
            summary=str(payload.get("summary", summary)),
            rationale=str(payload.get("rationale", "")),
            risk=risk,
        )
