"""add provider-scoped session inputs

Revision ID: 0005_session_inputs
Revises: 0004_clients
Create Date: 2026-10-22
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0005_session_inputs"
down_revision: str | None = "0004_clients"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("clients") as batch_op:
        batch_op.create_unique_constraint(
            "uq_clients_id_provider_id", ["id", "provider_id"]
        )

    op.create_table(
        "session_inputs",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("input_type", sa.String(length=32), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("file_reference", sa.String(length=1024), nullable=True),
        sa.Column("checksum", sa.String(length=64), nullable=True),
        sa.Column("reference_metadata", sa.JSON(), nullable=True),
        sa.Column(
            "processing_status",
            sa.String(length=16),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "input_type IN ('raw_text', 'file_reference')",
            name="ck_session_inputs_input_type",
        ),
        sa.CheckConstraint(
            "processing_status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_session_inputs_processing_status",
        ),
        sa.CheckConstraint(
            "(input_type = 'raw_text' AND raw_text IS NOT NULL AND file_reference IS NULL) "
            "OR (input_type = 'file_reference' AND raw_text IS NULL AND file_reference IS NOT NULL)",
            name="ck_session_inputs_source_matches_type",
        ),
        sa.ForeignKeyConstraint(
            ["client_id", "provider_id"],
            ["clients.id", "clients.provider_id"],
            name="fk_session_inputs_client_provider",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_session_inputs_provider_client_created",
        "session_inputs",
        ["provider_id", "client_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_session_inputs_provider_client_created", table_name="session_inputs"
    )
    op.drop_table("session_inputs")
    with op.batch_alter_table("clients") as batch_op:
        batch_op.drop_constraint("uq_clients_id_provider_id", type_="unique")
