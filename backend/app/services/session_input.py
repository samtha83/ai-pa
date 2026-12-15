import hashlib
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import SessionInput
from app.repositories import ClientRepository, SessionInputRepository
from app.schemas import SessionInputTextCreate


def list_session_inputs(
    session: Session, provider_id: str, client_id: str
) -> list[SessionInput] | None:
    if ClientRepository(session).get(provider_id, client_id) is None:
        return None
    return SessionInputRepository(session).list_for_client(provider_id, client_id)


def create_text_session_input(
    session: Session,
    provider_id: str,
    client_id: str,
    payload: SessionInputTextCreate,
) -> SessionInput | None:
    try:
        return SessionInputRepository(session).create(
            provider_id,
            client_id,
            input_type="raw_text",
            raw_text=payload.raw_text,
        )
    except ValueError:
        raise


def create_file_session_input(
    session: Session,
    provider_id: str,
    client_id: str,
    *,
    original_name: str,
    content_type: str,
    content: bytes,
) -> SessionInput | None:
    if ClientRepository(session).get(provider_id, client_id) is None:
        return None

    settings = get_settings()
    extension = Path(original_name).suffix.lower().lstrip(".")
    stored_name = f"{uuid4().hex}.{extension}"
    upload_dir = Path(settings.TRANSCRIPT_UPLOAD_DIR) / provider_id / client_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_path = upload_dir / stored_name
    storage_key = str(Path(provider_id) / client_id / stored_name)

    checksum = hashlib.sha256(content).hexdigest()
    try:
        stored_path.write_bytes(content)
        return SessionInputRepository(session).create(
            provider_id,
            client_id,
            input_type="file_reference",
            file_reference=storage_key,
            checksum=checksum,
            reference_metadata={
                "original_name": original_name,
                "content_type": content_type,
                "size_bytes": len(content),
                "storage_key": storage_key,
            },
        )
    except Exception:
        stored_path.unlink(missing_ok=True)
        raise
