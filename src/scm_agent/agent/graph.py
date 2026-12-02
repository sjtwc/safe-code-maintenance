from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from langgraph.graph import END, START, StateGraph

from scm_agent.agent.state import RunGraphState

if TYPE_CHECKING:
    from scm_agent.services.run_service import RunService


class RunGraph:
    """LangGraph orchestration for a maintenance run.

    The graph is intentionally narrow and linear with explicit failure branches.
    Domain state and audit records live in SQLite; the graph carries only routing
    identifiers.
    """

    def __init__(self, service: RunService) -> None:
        self._service = service
        self._graph = self._build()

    def _build(self) -> object:
        builder: StateGraph[RunGraphState] = StateGraph(RunGraphState)
        builder.add_node("validate_access", self._validate_access)
        builder.add_node("prepare_workspace", self._prepare_workspace)
        builder.add_node("analyze_and_baseline", self._analyze_and_baseline)
        builder.add_node("apply_change", self._apply_change)
        builder.add_node("guardrail_review", self._guardrail_review)
        builder.add_node("post_change_validation", self._post_change_validation)
        builder.add_node("create_draft_pr", self._create_draft_pr)
        builder.add_node("abandon", self._abandon)
        builder.add_node("fail", self._fail)

        builder.add_edge(START, "validate_access")
        builder.add_edge("validate_access", "prepare_workspace")
        builder.add_edge("prepare_workspace", "analyze_and_baseline")
        builder.add_conditional_edges(
            "analyze_and_baseline",
            self._route_after_analyze,
            {"apply_change": "apply_change", "abandon": "abandon"},
        )
        builder.add_edge("apply_change", "guardrail_review")
        builder.add_conditional_edges(
            "guardrail_review",
            self._route_after_guardrail,
            {"post_change_validation": "post_change_validation", "abandon": "abandon"},
        )
        builder.add_conditional_edges(
            "post_change_validation",
            self._route_after_validation,
            {"create_draft_pr": "create_draft_pr", "fail": "fail"},
        )
        builder.add_edge("create_draft_pr", END)
        builder.add_edge("abandon", END)
        builder.add_edge("fail", END)
        return builder.compile()

    def execute(self, run_id: str, repo_id: str, goal: str) -> None:
        graph = self._graph
        invoke = getattr(graph, "invoke", None)
        if invoke is None:  # pragma: no cover - compiled graph always has invoke
            raise TypeError("compiled graph has no invoke()")
        invoke({"run_id": run_id, "repo_id": repo_id, "goal": goal})

    def _validate_access(self, state: RunGraphState) -> dict[str, object]:
        self._service.stage_validate_access(state["run_id"], state["repo_id"])
        return {}

    def _prepare_workspace(self, state: RunGraphState) -> dict[str, object]:
        branch = self._service.stage_prepare_workspace(state["run_id"], state["repo_id"])
        return {"branch": branch}

    def _analyze_and_baseline(self, state: RunGraphState) -> dict[str, object]:
        candidate_id = self._service.stage_analyze_and_baseline(
            state["run_id"], state["repo_id"], state.get("goal", "auto")
        )
        return {"candidate_id": candidate_id or ""}

    def _apply_change(self, state: RunGraphState) -> dict[str, object]:
        self._service.stage_apply_change(state["run_id"])
        return {}

    def _guardrail_review(self, state: RunGraphState) -> dict[str, object]:
        passed = self._service.stage_guardrail_review(state["run_id"])
        return {"guardrail_passed": passed}

    def _post_change_validation(self, state: RunGraphState) -> dict[str, object]:
        passed = self._service.stage_post_change_validation(state["run_id"])
        return {"validation_passed": passed}

    def _create_draft_pr(self, state: RunGraphState) -> dict[str, object]:
        self._service.stage_create_draft_pr(state["run_id"])
        return {}

    def _abandon(self, state: RunGraphState) -> dict[str, object]:
        self._service.stage_abandon(state["run_id"], "No eligible candidate or guardrail rejection")
        return {}

    def _fail(self, state: RunGraphState) -> dict[str, object]:
        self._service.stage_fail(
            state["run_id"], "validation_failed", "Post-change validation failed"
        )
        return {}

    @staticmethod
    def _route_after_analyze(state: RunGraphState) -> Literal["apply_change", "abandon"]:
        return "apply_change" if state.get("candidate_id") else "abandon"

    @staticmethod
    def _route_after_guardrail(
        state: RunGraphState,
    ) -> Literal["post_change_validation", "abandon"]:
        return "post_change_validation" if state.get("guardrail_passed") else "abandon"

    @staticmethod
    def _route_after_validation(
        state: RunGraphState,
    ) -> Literal["create_draft_pr", "fail"]:
        return "create_draft_pr" if state.get("validation_passed") else "fail"
