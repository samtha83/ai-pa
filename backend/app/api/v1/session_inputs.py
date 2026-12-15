from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_provider
from app.core.config import get_settings
from app.db.session import get_db_session
from app.schemas import SessionInputRead, SessionInputTextCreate
from app.services import (
    create_file_session_input,
    create_text_session_input,
    list_session_inputs,
)


router = APIRouter()


@router.get("/clients/{client_id}/session-inputs", response_model=list[SessionInputRead])
def read_session_inputs(
    client_id: str,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
) -> list[SessionInputRead]:
    inputs = list_session_inputs(session, current_provider["provider_id"], client_id)
    if inputs is None:
        raise HTTPException(status_code=404, detail="Client not found.")
    return [SessionInputRead.model_validate(item) for item in inputs]


@router.post(
    "/clients/{client_id}/session-inputs/text",
    response_model=SessionInputRead,
    status_code=status.HTTP_201_CREATED,
)
def create_text_input(
    client_id: str,
    payload: SessionInputTextCreate,
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
) -> SessionInputRead:
    saved = create_text_session_input(
        session,
        current_provider["provider_id"],
        client_id,
        payload,
    )
    if saved is None:
        raise HTTPException(status_code=404, detail="Client not found.")
    return SessionInputRead.model_validate(saved)


@router.post(
    "/clients/{client_id}/session-inputs/file",
    response_model=SessionInputRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_file_input(
    client_id: str,
    transcript: UploadFile = File(...),
    current_provider: dict[str, str] = Depends(get_current_provider),
    session: Session = Depends(get_db_session),
) -> SessionInputRead:
    settings = get_settings()
    original_name = transcript.filename or ""
    extension = Path(original_name).suffix.lower().lstrip(".")

    if not original_name or extension not in settings.ALLOWED_TRANSCRIPT_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail="Transcript file must be a .txt, .md, or .vtt file.",
        )

    content_type = (transcript.content_type or "").lower()
    allowed_content_types = {"text/plain", "text/markdown", "text/vtt", "application/octet-stream"}
    if content_type not in allowed_content_types:
        raise HTTPException(status_code=422, detail="Unsupported transcript file type.")

    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = await transcript.read(1024 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > settings.MAX_TRANSCRIPT_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Transcript file is too large.")
        chunks.append(chunk)

    if size == 0:
        raise HTTPException(status_code=422, detail="Transcript file cannot be empty.")

    try:
        saved = create_file_session_input(
            session,
            current_provider["provider_id"],
            client_id,
            original_name=original_name,
            content_type=content_type,
            content=b"".join(chunks),
        )
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to save transcript file.",
        )
    if saved is None:
        raise HTTPException(status_code=404, detail="Client not found.")
    return SessionInputRead.model_validate(saved)
