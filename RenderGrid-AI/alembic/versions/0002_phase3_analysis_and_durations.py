"""Phase 3 columns for scene analysis metadata, frame_step, task durations, and uniqueness.

Revision ID: 0002_phase3_analysis_and_durations
Revises: 0001_initial_schema
Create Date: 2026-12-30 06:26:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0002_phase3_analysis_and_durations"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("projects") as batch_op:
        batch_op.add_column(sa.Column("analysis_metadata", sa.JSON(), nullable=True))

    with op.batch_alter_table("render_jobs") as batch_op:
        batch_op.add_column(
            sa.Column("frame_step", sa.Integer(), nullable=False, server_default="1")
        )
        batch_op.add_column(sa.Column("device_used", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("scene_features", sa.JSON(), nullable=True))

    with op.batch_alter_table("render_tasks") as batch_op:
        batch_op.add_column(sa.Column("duration_seconds", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("device_used", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("output_path", sa.String(length=512), nullable=True))
        batch_op.add_column(sa.Column("error_message", sa.Text(), nullable=True))
        batch_op.create_unique_constraint(
            "uq_render_tasks_job_frame", ["job_id", "frame_number"]
        )


def downgrade() -> None:
    with op.batch_alter_table("render_tasks") as batch_op:
        batch_op.drop_constraint("uq_render_tasks_job_frame", type_="unique")
        batch_op.drop_column("error_message")
        batch_op.drop_column("output_path")
        batch_op.drop_column("device_used")
        batch_op.drop_column("duration_seconds")

    with op.batch_alter_table("render_jobs") as batch_op:
        batch_op.drop_column("scene_features")
        batch_op.drop_column("device_used")
        batch_op.drop_column("frame_step")

    with op.batch_alter_table("projects") as batch_op:
        batch_op.drop_column("analysis_metadata")
