"""Initial RenderGrid AI schema with all 9 tables, enums, FKs, and indexes.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-30 06:22:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("user_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "role",
            sa.Enum("admin", "user", name="user_role", native_enum=False),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "workers",
        sa.Column("worker_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column("ip_address", sa.String(length=64), nullable=False),
        sa.Column("hardware", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("online", "idle", "busy", "offline", name="worker_status", native_enum=False),
            nullable=False,
        ),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("worker_id"),
        sa.UniqueConstraint("hostname"),
    )
    op.create_index("ix_workers_status", "workers", ["status"], unique=False)

    op.create_table(
        "projects",
        sa.Column("project_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("file_path", sa.String(length=512), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("project_id"),
    )
    op.create_index("ix_projects_user_id", "projects", ["user_id"], unique=False)

    op.create_table(
        "resource_metrics",
        sa.Column("metric_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=False),
        sa.Column("cpu", sa.Float(), nullable=False),
        sa.Column("gpu", sa.Float(), nullable=True),
        sa.Column("ram", sa.Float(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["worker_id"], ["workers.worker_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("metric_id"),
    )
    op.create_index("ix_resource_metrics_worker_id", "resource_metrics", ["worker_id"], unique=False)
    op.create_index("ix_resource_metrics_timestamp", "resource_metrics", ["timestamp"], unique=False)

    op.create_table(
        "render_jobs",
        sa.Column("job_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "queued",
                "running",
                "completed",
                "failed",
                "cancelled",
                name="job_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("frame_start", sa.Integer(), nullable=False),
        sa.Column("frame_end", sa.Integer(), nullable=False),
        sa.Column("frame_count", sa.Integer(), nullable=False),
        sa.Column("fps", sa.Integer(), nullable=False),
        sa.Column("engine", sa.String(length=50), nullable=False),
        sa.Column("device", sa.String(length=20), nullable=False),
        sa.Column("samples", sa.Integer(), nullable=False),
        sa.Column("resolution_x", sa.Integer(), nullable=False),
        sa.Column("resolution_y", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.project_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("job_id"),
    )
    op.create_index("ix_render_jobs_project_id", "render_jobs", ["project_id"], unique=False)
    op.create_index("ix_render_jobs_status", "render_jobs", ["status"], unique=False)
    op.create_index("ix_render_jobs_project_status", "render_jobs", ["project_id", "status"], unique=False)

    op.create_table(
        "render_outputs",
        sa.Column("output_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("video_path", sa.String(length=512), nullable=False),
        sa.Column("checksum", sa.String(length=128), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["render_jobs.job_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("output_id"),
    )
    op.create_index("ix_render_outputs_job_id", "render_outputs", ["job_id"], unique=False)

    op.create_table(
        "render_tasks",
        sa.Column("task_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("frame_number", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "running",
                "completed",
                "failed",
                "cancelled",
                name="task_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["render_jobs.job_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["worker_id"], ["workers.worker_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("task_id"),
    )
    op.create_index("ix_render_tasks_job_id", "render_tasks", ["job_id"], unique=False)
    op.create_index("ix_render_tasks_worker_id", "render_tasks", ["worker_id"], unique=False)
    op.create_index("ix_render_tasks_status", "render_tasks", ["status"], unique=False)
    op.create_index("ix_render_tasks_job_status", "render_tasks", ["job_id", "status"], unique=False)

    op.create_table(
        "task_attempts",
        sa.Column("attempt_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=True),
        sa.Column("duration", sa.Float(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["render_tasks.task_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["worker_id"], ["workers.worker_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("attempt_id"),
    )
    op.create_index("ix_task_attempts_task_id", "task_attempts", ["task_id"], unique=False)
    op.create_index("ix_task_attempts_worker_id", "task_attempts", ["worker_id"], unique=False)

    op.create_table(
        "ml_predictions",
        sa.Column("prediction_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.Integer(), nullable=True),
        sa.Column("predicted_time", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["render_tasks.task_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["worker_id"], ["workers.worker_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("prediction_id"),
    )
    op.create_index("ix_ml_predictions_task_id", "ml_predictions", ["task_id"], unique=False)
    op.create_index("ix_ml_predictions_worker_id", "ml_predictions", ["worker_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_ml_predictions_worker_id", table_name="ml_predictions")
    op.drop_index("ix_ml_predictions_task_id", table_name="ml_predictions")
    op.drop_table("ml_predictions")

    op.drop_index("ix_task_attempts_worker_id", table_name="task_attempts")
    op.drop_index("ix_task_attempts_task_id", table_name="task_attempts")
    op.drop_table("task_attempts")

    op.drop_index("ix_render_tasks_job_status", table_name="render_tasks")
    op.drop_index("ix_render_tasks_status", table_name="render_tasks")
    op.drop_index("ix_render_tasks_worker_id", table_name="render_tasks")
    op.drop_index("ix_render_tasks_job_id", table_name="render_tasks")
    op.drop_table("render_tasks")

    op.drop_index("ix_render_outputs_job_id", table_name="render_outputs")
    op.drop_table("render_outputs")

    op.drop_index("ix_render_jobs_project_status", table_name="render_jobs")
    op.drop_index("ix_render_jobs_status", table_name="render_jobs")
    op.drop_index("ix_render_jobs_project_id", table_name="render_jobs")
    op.drop_table("render_jobs")

    op.drop_index("ix_resource_metrics_timestamp", table_name="resource_metrics")
    op.drop_index("ix_resource_metrics_worker_id", table_name="resource_metrics")
    op.drop_table("resource_metrics")

    op.drop_index("ix_projects_user_id", table_name="projects")
    op.drop_table("projects")

    op.drop_index("ix_workers_status", table_name="workers")
    op.drop_table("workers")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
