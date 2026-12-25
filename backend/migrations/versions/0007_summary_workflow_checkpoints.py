"""add summary workflow checkpoint association

Revision ID: 0007_summary_workflow_checkpoints
Revises: 0006_summary_review_approval
Create Date: 2026-12-25
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0007_summary_workflow_checkpoints"
down_revision: str | None = "0006_summary_review_approval"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "summary_workflows",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("summary_id", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("workflow_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["summary_id", "provider_id"],
            ["summaries.id", "summaries.provider_id"],
            name="fk_summary_workflows_summary_provider",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("summary_id", name="uq_summary_workflows_summary"),
        sa.UniqueConstraint("workflow_id", name="uq_summary_workflows_workflow"),
    )


def downgrade() -> None:
    op.drop_table("summary_workflows")
