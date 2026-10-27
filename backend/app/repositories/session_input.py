from collections.abc import Mapping
import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Client, SessionInput


class SessionInputRepository:
    _INPUT_TYPES = {"raw_text", "file_reference"}
    _PROCESSING_STATUSES = {"pending", "processing", "completed", "failed"}

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        provider_id: str,
        client_id: str,
        *,
        input_type: str,
        raw_text: str | None = None,
        file_reference: str | None = None,
        checksum: str | None = None,
        reference_metadata: Mapping[str, object] | None = None,
    ) -> SessionInput | None:
        client = self.session.scalar(
            select(Client).where(
                Client.id == client_id,
                Client.provider_id == provider_id,
            )
        )
        if client is None:
            return None

        if input_type not in self._INPUT_TYPES:
            raise ValueError(f"Unsupported session input type: {input_type}")

        if input_type == "raw_text":
            if not raw_text or not raw_text.strip() or file_reference is not None:
                raise ValueError("Raw-text inputs require non-empty text only")
            content_checksum = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
            if checksum is not None and checksum != content_checksum:
                raise ValueError("Raw-text checksum does not match the input")
            checksum = content_checksum
        elif (
            not file_reference
            or not file_reference.strip()
            or raw_text is not None
        ):
            raise ValueError("File-reference inputs require a reference only")

        session_input = SessionInput(
            provider_id=provider_id,
            client_id=client_id,
            input_type=input_type,
            raw_text=raw_text,
            file_reference=file_reference,
            checksum=checksum,
            reference_metadata=(
                dict(reference_metadata) if reference_metadata is not None else None
            ),
        )
        self.session.add(session_input)
        self.session.commit()
        self.session.refresh(session_input)
        return session_input

    def list_for_client(
        self, provider_id: str, client_id: str
    ) -> list[SessionInput]:
        statement = (
            select(SessionInput)
            .where(
                SessionInput.provider_id == provider_id,
                SessionInput.client_id == client_id,
            )
            .order_by(SessionInput.created_at, SessionInput.id)
        )
        return list(self.session.scalars(statement))

    def get(self, provider_id: str, session_input_id: str) -> SessionInput | None:
        statement = select(SessionInput).where(
            SessionInput.provider_id == provider_id,
            SessionInput.id == session_input_id,
        )
        return self.session.scalar(statement)

    def update_processing_status(
        self, provider_id: str, session_input_id: str, status: str
    ) -> SessionInput | None:
        if status not in self._PROCESSING_STATUSES:
            raise ValueError(f"Unsupported session input processing status: {status}")

        session_input = self.get(provider_id, session_input_id)
        if session_input is None:
            return None

        session_input.processing_status = status
        self.session.commit()
        self.session.refresh(session_input)
        return session_input
