from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SessionInput(Base):
    __tablename__ = "session_inputs"
    __table_args__ = (
        CheckConstraint(
            "input_type IN ('raw_text', 'file_reference')",
            name="ck_session_inputs_input_type",
        ),
        CheckConstraint(
            "processing_status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_session_inputs_processing_status",
        ),
        CheckConstraint(
            "(input_type = 'raw_text' AND raw_text IS NOT NULL AND file_reference IS NULL) "
            "OR (input_type = 'file_reference' AND raw_text IS NULL AND file_reference IS NOT NULL)",
            name="ck_session_inputs_source_matches_type",
        ),
        UniqueConstraint(
            "id",
            "provider_id",
            "client_id",
            name="uq_session_inputs_id_provider_client",
        ),
        ForeignKeyConstraint(
            ["client_id", "provider_id"],
            ["clients.id", "clients.provider_id"],
            name="fk_session_inputs_client_provider",
            ondelete="CASCADE",
        ),
        Index(
            "ix_session_inputs_provider_client_created",
            "provider_id",
            "client_id",
            "created_at",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: uuid4().hex
    )
    client_id: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    input_type: Mapped[str] = mapped_column(String(32), nullable=False)
    raw_text: Mapped[str | None] = mapped_column(Text)
    file_reference: Mapped[str | None] = mapped_column(String(1024))
    checksum: Mapped[str | None] = mapped_column(String(64))
    reference_metadata: Mapped[dict[str, object] | None] = mapped_column(JSON)
    processing_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
