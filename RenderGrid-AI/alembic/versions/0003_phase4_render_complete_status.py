"""Phase 4 migration updating render_jobs.status enum constraint to include render_complete.

Revision ID: 0003_phase4_render_complete_status
Revises: 0002_phase3_analysis_and_durations
Create Date: 2026-12-30 06:29:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0003_phase4_render_complete_status"
down_revision: str | None = "0002_phase3_analysis_and_durations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("render_jobs") as batch_op:
        batch_op.alter_column(
            "status",
            existing_type=sa.Enum(
                "queued",
                "running",
                "completed",
                "failed",
                "cancelled",
                name="job_status",
                native_enum=False,
            ),
            type_=sa.Enum(
                "queued",
                "running",
                "render_complete",
                "completed",
                "failed",
                "cancelled",
                name="job_status",
                native_enum=False,
            ),
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("render_jobs") as batch_op:
        batch_op.alter_column(
            "status",
            existing_type=sa.Enum(
                "queued",
                "running",
                "render_complete",
                "completed",
                "failed",
                "cancelled",
                name="job_status",
                native_enum=False,
            ),
            type_=sa.Enum(
                "queued",
                "running",
                "completed",
                "failed",
                "cancelled",
                name="job_status",
                native_enum=False,
            ),
            existing_nullable=False,
        )
