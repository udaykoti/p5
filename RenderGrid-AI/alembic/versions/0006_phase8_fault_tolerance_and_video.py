"""Phase 8: fault tolerance, recovery latency, attempt status, and video output metadata."""

from alembic import op
import sqlalchemy as sa

revision = "0006_phase8_fault_tolerance_and_video"
down_revision = "0005_phase7_ml_predictions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("render_jobs") as batch_op:
        batch_op.add_column(sa.Column("warning_message", sa.Text(), nullable=True))

    with op.batch_alter_table("workers") as batch_op:
        batch_op.add_column(
            sa.Column("needs_reregister", sa.Integer(), nullable=False, server_default="0")
        )

    with op.batch_alter_table("render_tasks") as batch_op:
        batch_op.add_column(sa.Column("detected_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("last_failed_worker_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("recovery_latency_seconds", sa.Float(), nullable=True))

    with op.batch_alter_table("task_attempts") as batch_op:
        batch_op.add_column(
            sa.Column("status", sa.String(length=32), nullable=False, server_default="running")
        )
        batch_op.add_column(sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table("render_outputs") as batch_op:
        batch_op.add_column(sa.Column("frame_count", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("duration_seconds", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("resolution_x", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("resolution_y", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("codec", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("render_outputs") as batch_op:
        batch_op.drop_column("created_at")
        batch_op.drop_column("codec")
        batch_op.drop_column("resolution_y")
        batch_op.drop_column("resolution_x")
        batch_op.drop_column("duration_seconds")
        batch_op.drop_column("frame_count")

    with op.batch_alter_table("task_attempts") as batch_op:
        batch_op.drop_column("finished_at")
        batch_op.drop_column("status")

    with op.batch_alter_table("render_tasks") as batch_op:
        batch_op.drop_column("recovery_latency_seconds")
        batch_op.drop_column("last_failed_worker_id")
        batch_op.drop_column("detected_at")

    with op.batch_alter_table("workers") as batch_op:
        batch_op.drop_column("needs_reregister")

    with op.batch_alter_table("render_jobs") as batch_op:
        batch_op.drop_column("warning_message")
