import sqlite3
from typing import Literal, TypedDict
from uuid import uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.schemas.summary import SummaryReviewRead
from app.services.summary_generation import (
    SummaryDraftGenerator,
    generate_summary_draft,
)
from app.services.summary_review import (
    approve_summary,
    create_summary_review,
    _review_read,
    reject_summary,
)


class SummaryWorkflowDecisionInvalid(Exception):
    pass


class SummaryWorkflowProviderMismatch(Exception):
    pass


class SummaryWorkflowNotFound(Exception):
    pass


class SummaryWorkflowState(TypedDict, total=False):
    workflow_id: str
    provider_id: str
    session_input_id: str
    summary_id: str
    draft: dict[str, object]
    decision: str
    expected_version: int


def _checkpoint_path() -> str:
    database_url = get_settings().DATABASE_URL
    if database_url.startswith("sqlite:///"):
        database_path = database_url.removeprefix("sqlite:///")
        if database_path == ":memory:":
            return ":memory:"
        return database_path.rsplit("/", 1)[0] + "/summary-checkpoints.sqlite"
    raise RuntimeError("Summary workflows require a SQLite DATABASE_URL.")


_checkpoint_connection = sqlite3.connect(
    _checkpoint_path(),
    check_same_thread=False,
)
_checkpointer = SqliteSaver(_checkpoint_connection)


def _compile_workflow(
    session: Session,
    generator: SummaryDraftGenerator | None,
):
    def validate_and_generate(state: SummaryWorkflowState) -> SummaryWorkflowState:
        draft = generate_summary_draft(
            session,
            state["provider_id"],
            state["session_input_id"],
            generator,
        )
        if draft is None:
            raise SummaryWorkflowNotFound("Session input not found.")
        return {"draft": draft.model_dump(mode="json")}

    def persist_draft(state: SummaryWorkflowState) -> SummaryWorkflowState:
        draft = state["draft"]
        from app.schemas.summary import SummaryDraftRead

        saved = create_summary_review(
            session,
            state["provider_id"],
            SummaryDraftRead.model_validate(draft),
        )
        if saved is None:
            raise SummaryWorkflowNotFound("Session input not found.")
        from app.repositories import SummaryRepository

        SummaryRepository(session).create_workflow(
            state["provider_id"],
            saved.id,
            state["workflow_id"],
        )
        return {"summary_id": saved.id}

    def provider_checkpoint(state: SummaryWorkflowState) -> SummaryWorkflowState:
        decision = interrupt(
            {
                "type": "provider_summary_review",
                "workflow_id": state["workflow_id"],
                "provider_id": state["provider_id"],
                "summary_id": state["summary_id"],
                "expected_version": state.get("draft") and 1,
            }
        )
        if not isinstance(decision, dict):
            raise SummaryWorkflowDecisionInvalid("A provider decision is required.")

        decision_provider = decision.get("provider_id")
        if decision_provider != state["provider_id"]:
            raise SummaryWorkflowProviderMismatch(
                "The decision provider does not own this summary workflow."
            )

        requested_decision = decision.get("decision")
        if requested_decision not in {"approve", "reject"}:
            raise SummaryWorkflowDecisionInvalid(
                "Decision must be either 'approve' or 'reject'."
            )
        expected_version = decision.get("expected_version")
        if not isinstance(expected_version, int) or expected_version < 1:
            raise SummaryWorkflowDecisionInvalid("A valid summary version is required.")

        return {
            "decision": requested_decision,
            "expected_version": expected_version,
        }

    def apply_decision(state: SummaryWorkflowState) -> SummaryWorkflowState:
        if state["decision"] == "approve":
            approve_summary(
                session,
                state["provider_id"],
                state["summary_id"],
                state["expected_version"],
            )
        else:
            reject_summary(
                session,
                state["provider_id"],
                state["summary_id"],
                state["expected_version"],
            )
        return state

    builder = StateGraph(SummaryWorkflowState)
    builder.add_node("validate_and_generate", validate_and_generate)
    builder.add_node("persist_draft", persist_draft)
    builder.add_node("provider_checkpoint", provider_checkpoint)
    builder.add_node("apply_decision", apply_decision)
    builder.add_edge(START, "validate_and_generate")
    builder.add_edge("validate_and_generate", "persist_draft")
    builder.add_edge("persist_draft", "provider_checkpoint")
    builder.add_edge("provider_checkpoint", "apply_decision")
    builder.add_edge("apply_decision", END)
    return builder.compile(checkpointer=_checkpointer)


def start_summary_workflow(
    session: Session,
    provider_id: str,
    session_input_id: str,
    generator: SummaryDraftGenerator | None = None,
) -> tuple[SummaryReviewRead | None, str]:
    workflow_id = uuid4().hex
    graph = _compile_workflow(session, generator)
    config = {"configurable": {"thread_id": workflow_id}}
    graph.invoke(
        {
            "workflow_id": workflow_id,
            "provider_id": provider_id,
            "session_input_id": session_input_id,
        },
        config,
    )
    state = graph.get_state(config)
    summary_id = state.values.get("summary_id")
    if summary_id is None:
        return None, workflow_id

    from app.models import Summary
    from app.repositories import SummaryRepository

    summary = SummaryRepository(session).get(provider_id, summary_id)
    if summary is None:
        return None, workflow_id
    return _review_read(session, provider_id, summary), workflow_id


def resume_summary_workflow(
    session: Session,
    provider_id: str,
    summary_id: str,
    expected_version: int,
    decision: Literal["approve", "reject"],
) -> SummaryReviewRead | None:
    from app.repositories import SummaryRepository

    repository = SummaryRepository(session)
    workflow = repository.get_workflow(provider_id, summary_id)
    if workflow is None:
        if repository.get_workflow_by_summary(summary_id) is not None:
            raise SummaryWorkflowProviderMismatch(
                "The decision provider does not own this summary workflow."
            )
        raise SummaryWorkflowNotFound("No resumable summary workflow checkpoint exists.")

    summary = repository.get(provider_id, summary_id)
    if summary is None:
        raise SummaryWorkflowNotFound("The summary workflow checkpoint is invalid.")
    if summary.status != "draft":
        raise SummaryWorkflowDecisionInvalid(
            "The summary is no longer awaiting provider decision."
        )

    workflow_id = workflow.workflow_id
    graph = _compile_workflow(session, None)
    config = {"configurable": {"thread_id": workflow_id}}
    state = graph.get_state(config)
    if state is None:
        raise SummaryWorkflowNotFound("The summary workflow checkpoint is unavailable.")

    if not state.next:
        raise SummaryWorkflowDecisionInvalid(
            "The summary workflow checkpoint is no longer awaiting a decision."
        )

    values = state.values
    if values.get("provider_id") != provider_id:
        raise SummaryWorkflowProviderMismatch(
            "The decision provider does not own this summary workflow."
        )
    if values.get("summary_id") != summary_id:
        raise SummaryWorkflowNotFound("The summary workflow checkpoint is invalid.")

    graph.invoke(
        Command(
            resume={
                "decision": decision,
                "provider_id": provider_id,
                "expected_version": expected_version,
            }
        ),
        config,
    )

    summary = repository.get(provider_id, summary_id)
    if summary is None:
        return None
    return _review_read(session, provider_id, summary)


def reset_summary_workflow_checkpoints() -> None:
    """Test helper for isolating in-process workflow checkpoints."""
    global _checkpoint_connection, _checkpointer
    _checkpoint_connection.close()
    _checkpoint_connection = sqlite3.connect(
        ":memory:",
        check_same_thread=False,
    )
    _checkpointer = SqliteSaver(_checkpoint_connection)


__all__ = [
    "SummaryWorkflowDecisionInvalid",
    "SummaryWorkflowNotFound",
    "SummaryWorkflowProviderMismatch",
    "resume_summary_workflow",
    "start_summary_workflow",
]
