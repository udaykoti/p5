"""Phase 10A: persistent ECT decision records table for ml_ect scheduling."""

from alembic import op
import sqlalchemy as sa

revision = "0007_phase10a_ect_decisions"
down_revision = "0006_phase8_fault_tolerance_and_video"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ect_decisions",
        sa.Column("decision_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("candidate_worker_id", sa.Integer(), nullable=True),
        sa.Column("selected_worker_id", sa.Integer(), nullable=True),
        sa.Column("is_selected", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("queue_workload_seconds", sa.Float(), nullable=False),
        sa.Column("predicted_render_seconds", sa.Float(), nullable=False),
        sa.Column("transfer_overhead_seconds", sa.Float(), nullable=False),
        sa.Column("estimated_completion_time", sa.Float(), nullable=False),
        sa.Column("model_version", sa.String(length=120), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["render_jobs.job_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["render_tasks.task_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["candidate_worker_id"], ["workers.worker_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["selected_worker_id"], ["workers.worker_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("decision_id"),
    )
    op.create_index("ix_ect_decisions_job_id", "ect_decisions", ["job_id"])
    op.create_index("ix_ect_decisions_candidate_worker_id", "ect_decisions", ["candidate_worker_id"])
    op.create_index("ix_ect_decisions_job_decided", "ect_decisions", ["job_id", "decided_at"])
    op.create_index("ix_ect_decisions_task", "ect_decisions", ["task_id"])


def downgrade() -> None:
    op.drop_index("ix_ect_decisions_task", table_name="ect_decisions")
    op.drop_index("ix_ect_decisions_job_decided", table_name="ect_decisions")
    op.drop_index("ix_ect_decisions_candidate_worker_id", table_name="ect_decisions")
    op.drop_index("ix_ect_decisions_job_id", table_name="ect_decisions")
    op.drop_table("ect_decisions")
