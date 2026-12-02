from __future__ import annotations

import pytest

from scm_agent.adapters.model.client import (
    OpenAIModelClient,
    _extract_json,
    load_prompt,
)
from scm_agent.domain.errors import ModelError


class _Response:
    def __init__(self, content: str) -> None:
        self.content = content


class _FakeLLM:
    def __init__(self, content: str) -> None:
        self.content = content

    def invoke(self, messages: object) -> _Response:
        return _Response(self.content)


def test_extract_json_plain_and_fenced() -> None:
    assert _extract_json('{"a": 1}') == {"a": 1}
    assert _extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert _extract_json('prefix {"a": 1} suffix') == {"a": 1}


def test_extract_json_rejects_invalid() -> None:
    with pytest.raises(ModelError):
        _extract_json("not json")


def test_prompts_load() -> None:
    assert "UNTRUSTED DATA" in load_prompt("system.md")
    assert "{{target}}" in load_prompt("bug_fix.md")


def test_propose_patch_with_fake_llm() -> None:
    client = OpenAIModelClient.__new__(OpenAIModelClient)
    client._llm = _FakeLLM(  # type: ignore[attr-defined]
        '{"summary": "fix", "rationale": "why", "risk": "medium", "files": {"a.py": "VALUE=1\\n"}}'
    )
    patch = client.propose_patch(
        candidate_kind="bug_fix",
        target="pytest",
        summary="fix pytest",
        failure_context="failure",
        files_context="code",
    )
    assert patch.files == {"a.py": "VALUE=1\n"}
    assert patch.risk.value == "medium"


def test_propose_patch_rejects_invalid_files() -> None:
    client = OpenAIModelClient.__new__(OpenAIModelClient)
    client._llm = _FakeLLM('{"files": []}')  # type: ignore[attr-defined]
    with pytest.raises(ModelError):
        client.propose_patch(
            candidate_kind="bug_fix",
            target="pytest",
            summary="fix",
            failure_context="",
            files_context="",
        )
