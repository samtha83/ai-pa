from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    JSON,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Summary(Base):
    __tablename__ = "summaries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'rejected', 'approved')",
            name="ck_summaries_status",
        ),
        CheckConstraint(
            "current_version >= 1",
            name="ck_summaries_current_version",
        ),
        ForeignKeyConstraint(
            ["client_id", "provider_id"],
            ["clients.id", "clients.provider_id"],
            name="fk_summaries_client_provider",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["session_input_id", "provider_id", "client_id"],
            [
                "session_inputs.id",
                "session_inputs.provider_id",
                "session_inputs.client_id",
            ],
            name="fk_summaries_source_input_scope",
            ondelete="CASCADE",
        ),
        Index(
            "ix_summaries_provider_client_updated",
            "provider_id",
            "client_id",
            "updated_at",
        ),
        UniqueConstraint("id", "provider_id", name="uq_summaries_id_provider"),
    )

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: uuid4().hex
    )
    client_id: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    session_input_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    current_version: Mapped[int] = mapped_column(nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class SummaryVersion(Base):
    __tablename__ = "summary_versions"
    __table_args__ = (
        CheckConstraint("version_number >= 1", name="ck_summary_versions_number"),
        ForeignKeyConstraint(
            ["summary_id", "provider_id"],
            ["summaries.id", "summaries.provider_id"],
            name="fk_summary_versions_summary_provider",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "summary_id",
            "version_number",
            name="uq_summary_versions_summary_number",
        ),
        UniqueConstraint(
            "id",
            "summary_id",
            "provider_id",
            name="uq_summary_versions_id_scope",
        ),
        Index(
            "ix_summary_versions_summary_number",
            "summary_id",
            "version_number",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: uuid4().hex
    )
    summary_id: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False)
    content: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SummaryWorkflow(Base):
    __tablename__ = "summary_workflows"
    __table_args__ = (
        ForeignKeyConstraint(
            ["summary_id", "provider_id"],
            ["summaries.id", "summaries.provider_id"],
            name="fk_summary_workflows_summary_provider",
            ondelete="CASCADE",
        ),
        UniqueConstraint("summary_id", name="uq_summary_workflows_summary"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: uuid4().hex)
    summary_id: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SummaryApprovalEvent(Base):
    __tablename__ = "summary_approval_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["summary_id", "provider_id"],
            ["summaries.id", "summaries.provider_id"],
            name="fk_summary_approval_events_summary_provider",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["version_id", "summary_id", "provider_id"],
            [
                "summary_versions.id",
                "summary_versions.summary_id",
                "summary_versions.provider_id",
            ],
            name="fk_summary_approval_events_version_scope",
            ondelete="CASCADE",
        ),
        UniqueConstraint("summary_id", name="uq_summary_approval_events_summary"),
        Index("ix_summary_approval_events_provider_created", "provider_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: uuid4().hex
    )
    summary_id: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    version_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
