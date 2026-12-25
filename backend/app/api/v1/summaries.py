from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_provider
from app.db.session import get_db_session
from app.schemas import (
    SummaryDraftRead,
    SummaryReviewCreate,
    SummaryReviewRead,
    SummaryReviewUpdate,
    SummaryVersionExpectation,
    SummaryVersionRead,
)
from app.services.summary_generation import (
    SummaryGenerationFailed,
    SummaryGenerationNotConfigured,
    SummarySourceTooLarge,
    SummarySourceUnavailable,
    generate_summary_draft,
)
from app.services.summary_review import (
    SummaryDraftGenerator,
    SummaryInvalidTransition,
    SummaryReviewInputInvalid,
    SummaryVersionConflict,
    approve_summary,
    create_summary_review,
    get_summary_review,
    list_client_summaries,
    list_summary_versions,
    regenerate_summary_draft,
    reject_summary,
    update_summary_draft,
)
from app.services.summary_generation import OpenAISummaryGenerator
from app.repositories import SummaryRepository
from app.services.summary_orchestration import (
    SummaryWorkflowDecisionInvalid,
    SummaryWorkflowNotFound,
    SummaryWorkflowProviderMismatch,
    resume_summary_workflow,
    start_summary_workflow,
)


router = APIRouter()


def get_summary_generator() -> SummaryDraftGenerator:
    return OpenAISummaryGenerator()


@router.post(
    "/session-inputs/{session_input_id}/summary-draft",
    response_model=SummaryDraftRead,
)
def create_summary_draft(
    session_input_id: str,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
    generator: SummaryDraftGenerator = Depends(get_summary_generator),
) -> SummaryDraftRead:
    try:
        draft = generate_summary_draft(
            session,
            current_provider["provider_id"],
            session_input_id,
            generator,
        )
    except SummaryGenerationNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except SummarySourceTooLarge as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except SummarySourceUnavailable as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except SummaryGenerationFailed as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if draft is None:
        raise HTTPException(status_code=404, detail="Session input not found.")
    return draft


@router.post(
    "/session-inputs/{session_input_id}/summary-workflow",
    response_model=SummaryReviewRead,
    status_code=201,
)
def start_saved_summary_workflow(
    session_input_id: str,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
    generator: SummaryDraftGenerator = Depends(get_summary_generator),
) -> SummaryReviewRead:
    try:
        summary, _workflow_id = start_summary_workflow(
            session,
            current_provider["provider_id"],
            session_input_id,
            generator,
        )
    except SummaryGenerationNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except SummarySourceTooLarge as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except SummarySourceUnavailable as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except SummaryGenerationFailed as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if summary is None:
        raise HTTPException(status_code=404, detail="Session input not found.")
    return summary


@router.get(
    "/clients/{client_id}/summaries",
    response_model=list[SummaryReviewRead],
)
def read_client_summaries(
    client_id: str,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
) -> list[SummaryReviewRead]:
    summaries = list_client_summaries(
        session, current_provider["provider_id"], client_id
    )
    if summaries is None:
        raise HTTPException(status_code=404, detail="Client not found.")
    return summaries


@router.post(
    "/session-inputs/{session_input_id}/summaries",
    response_model=SummaryReviewRead,
    status_code=201,
)
def save_generated_summary(
    session_input_id: str,
    payload: SummaryReviewCreate,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
) -> SummaryReviewRead:
    if payload.content.session_input_id != session_input_id:
        raise HTTPException(
            status_code=422,
            detail="Summary content must match the requested session input.",
        )
    try:
        summary = create_summary_review(
            session, current_provider["provider_id"], payload.content
        )
    except SummaryReviewInputInvalid as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SummarySourceUnavailable as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if summary is None:
        raise HTTPException(status_code=404, detail="Session input not found.")
    return summary


@router.get(
    "/summaries/{summary_id}",
    response_model=SummaryReviewRead,
)
def read_summary(
    summary_id: str,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
) -> SummaryReviewRead:
    summary = get_summary_review(
        session, current_provider["provider_id"], summary_id
    )
    if summary is None:
        raise HTTPException(status_code=404, detail="Summary not found.")
    return summary


@router.get(
    "/summaries/{summary_id}/versions",
    response_model=list[SummaryVersionRead],
)
def read_summary_versions(
    summary_id: str,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
) -> list[SummaryVersionRead]:
    versions = list_summary_versions(
        session, current_provider["provider_id"], summary_id
    )
    if versions is None:
        raise HTTPException(status_code=404, detail="Summary not found.")
    return versions


@router.put(
    "/summaries/{summary_id}",
    response_model=SummaryReviewRead,
)
def save_summary_edits(
    summary_id: str,
    payload: SummaryReviewUpdate,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
) -> SummaryReviewRead:
    try:
        summary = update_summary_draft(
            session, current_provider["provider_id"], summary_id, payload
        )
    except SummaryReviewInputInvalid as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SummarySourceUnavailable as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except SummaryInvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SummaryVersionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if summary is None:
        raise HTTPException(status_code=404, detail="Summary not found.")
    return summary


@router.post(
    "/summaries/{summary_id}/regenerate",
    response_model=SummaryReviewRead,
)
def regenerate_saved_summary(
    summary_id: str,
    payload: SummaryVersionExpectation,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
    generator: SummaryDraftGenerator = Depends(get_summary_generator),
) -> SummaryReviewRead:
    try:
        summary = regenerate_summary_draft(
            session,
            current_provider["provider_id"],
            summary_id,
            payload.expected_version,
            generator,
        )
    except SummaryGenerationNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except SummarySourceTooLarge as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except SummarySourceUnavailable as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except SummaryGenerationFailed as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except SummaryInvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SummaryVersionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SummaryReviewInputInvalid as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if summary is None:
        raise HTTPException(status_code=404, detail="Summary not found.")
    return summary


@router.post(
    "/summaries/{summary_id}/reject",
    response_model=SummaryReviewRead,
)
def reject_saved_summary(
    summary_id: str,
    payload: SummaryVersionExpectation,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
) -> SummaryReviewRead:
    try:
        repository = SummaryRepository(session)
        workflow = repository.get_workflow(
            current_provider["provider_id"], summary_id
        )
        if workflow is not None:
            summary = resume_summary_workflow(
                session,
                current_provider["provider_id"],
                summary_id,
                payload.expected_version,
                "reject",
            )
        elif repository.get_workflow_by_summary(summary_id) is not None:
            raise SummaryWorkflowProviderMismatch(
                "The decision provider does not own this summary workflow."
            )
        else:
            summary = reject_summary(
                session,
                current_provider["provider_id"],
                summary_id,
                payload.expected_version,
            )
    except SummaryWorkflowDecisionInvalid as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SummaryWorkflowProviderMismatch as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SummaryInvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SummaryVersionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if summary is None:
        raise HTTPException(status_code=404, detail="Summary not found.")
    return summary


@router.post(
    "/summaries/{summary_id}/approve",
    response_model=SummaryReviewRead,
)
def approve_saved_summary(
    summary_id: str,
    payload: SummaryVersionExpectation,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
) -> SummaryReviewRead:
    try:
        repository = SummaryRepository(session)
        workflow = repository.get_workflow(
            current_provider["provider_id"], summary_id
        )
        if workflow is not None:
            summary = resume_summary_workflow(
                session,
                current_provider["provider_id"],
                summary_id,
                payload.expected_version,
                "approve",
            )
        elif repository.get_workflow_by_summary(summary_id) is not None:
            raise SummaryWorkflowProviderMismatch(
                "The decision provider does not own this summary workflow."
            )
        else:
            summary = approve_summary(
                session,
                current_provider["provider_id"],
                summary_id,
                payload.expected_version,
            )
    except SummaryWorkflowDecisionInvalid as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SummaryWorkflowProviderMismatch as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SummaryInvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SummaryVersionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if summary is None:
        raise HTTPException(status_code=404, detail="Summary not found.")
    return summary
