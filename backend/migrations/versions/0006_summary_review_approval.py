"""add persistent summaries, immutable versions, and approval audit records

Revision ID: 0006_summary_review_approval
Revises: 0005_session_inputs
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0006_summary_review_approval"
down_revision: str | None = "0005_session_inputs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("session_inputs") as batch_op:
        batch_op.create_unique_constraint(
            "uq_session_inputs_id_provider_client",
            ["id", "provider_id", "client_id"],
        )

    op.create_table(
        "summaries",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("session_input_id", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="draft",
            nullable=False,
        ),
        sa.Column("current_version", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'rejected', 'approved')",
            name="ck_summaries_status",
        ),
        sa.CheckConstraint(
            "current_version >= 1",
            name="ck_summaries_current_version",
        ),
        sa.ForeignKeyConstraint(
            ["client_id", "provider_id"],
            ["clients.id", "clients.provider_id"],
            name="fk_summaries_client_provider",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_input_id", "provider_id", "client_id"],
            [
                "session_inputs.id",
                "session_inputs.provider_id",
                "session_inputs.client_id",
            ],
            name="fk_summaries_source_input_scope",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "provider_id", name="uq_summaries_id_provider"),
    )
    op.create_index(
        "ix_summaries_provider_client_updated",
        "summaries",
        ["provider_id", "client_id", "updated_at"],
    )

    op.create_table(
        "summary_versions",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("summary_id", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "version_number >= 1",
            name="ck_summary_versions_number",
        ),
        sa.ForeignKeyConstraint(
            ["summary_id", "provider_id"],
            ["summaries.id", "summaries.provider_id"],
            name="fk_summary_versions_summary_provider",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "summary_id",
            "version_number",
            name="uq_summary_versions_summary_number",
        ),
        sa.UniqueConstraint(
            "id",
            "summary_id",
            "provider_id",
            name="uq_summary_versions_id_scope",
        ),
    )
    op.create_index(
        "ix_summary_versions_summary_number",
        "summary_versions",
        ["summary_id", "version_number"],
    )

    op.create_table(
        "summary_approval_events",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("summary_id", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("version_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["summary_id", "provider_id"],
            ["summaries.id", "summaries.provider_id"],
            name="fk_summary_approval_events_summary_provider",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "summary_id", "provider_id"],
            [
                "summary_versions.id",
                "summary_versions.summary_id",
                "summary_versions.provider_id",
            ],
            name="fk_summary_approval_events_version_scope",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "summary_id",
            name="uq_summary_approval_events_summary",
        ),
    )
    op.create_index(
        "ix_summary_approval_events_provider_created",
        "summary_approval_events",
        ["provider_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_summary_approval_events_provider_created",
        table_name="summary_approval_events",
    )
    op.drop_table("summary_approval_events")
    op.drop_index(
        "ix_summary_versions_summary_number",
        table_name="summary_versions",
    )
    op.drop_table("summary_versions")
    op.drop_index(
        "ix_summaries_provider_client_updated",
        table_name="summaries",
    )
    op.drop_table("summaries")
    with op.batch_alter_table("session_inputs") as batch_op:
        batch_op.drop_constraint(
            "uq_session_inputs_id_provider_client",
            type_="unique",
        )
