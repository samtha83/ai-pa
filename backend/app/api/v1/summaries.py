from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_provider
from app.db.session import get_db_session
from app.schemas import SummaryDraftRead
from app.services.summary_generation import (
    OpenAISummaryGenerator,
    SummaryDraftGenerator,
    SummaryGenerationFailed,
    SummaryGenerationNotConfigured,
    SummarySourceTooLarge,
    SummarySourceUnavailable,
    generate_summary_draft,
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
