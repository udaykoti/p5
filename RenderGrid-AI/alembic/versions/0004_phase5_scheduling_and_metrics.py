"""Phase 5 migration adding detailed resource metrics, scheduler columns, and scheduler_state table.

Revision ID: 0004_phase5_scheduling_and_metrics
Revises: 0003_phase4_render_complete_status
Create Date: 2026-12-30 06:34:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0004_phase5_scheduling_and_metrics"
down_revision: str | None = "0003_phase4_render_complete_status"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("render_jobs") as batch_op:
        batch_op.add_column(sa.Column("scheduler_mode", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("static_ranges", sa.JSON(), nullable=True))

    with op.batch_alter_table("resource_metrics") as batch_op:
        batch_op.add_column(sa.Column("cpu_per_core", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("cpu_freq_mhz", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("gpu_name", sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column("gpu_vram_used_mb", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("gpu_vram_total_mb", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("gpu_temp_c", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("ram_total_gb", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("ram_available_gb", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("disk_free_gb", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("network_latency_ms", sa.Float(), nullable=True))

    with op.batch_alter_table("task_attempts") as batch_op:
        batch_op.add_column(sa.Column("assigned_scheduler", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("queue_state", sa.JSON(), nullable=True))

    op.create_table(
        "scheduler_state",
        sa.Column("key", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("value_json", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("scheduler_state")

    with op.batch_alter_table("task_attempts") as batch_op:
        batch_op.drop_column("queue_state")
        batch_op.drop_column("assigned_scheduler")

    with op.batch_alter_table("resource_metrics") as batch_op:
        batch_op.drop_column("network_latency_ms")
        batch_op.drop_column("disk_free_gb")
        batch_op.drop_column("ram_available_gb")
        batch_op.drop_column("ram_total_gb")
        batch_op.drop_column("gpu_temp_c")
        batch_op.drop_column("gpu_vram_total_mb")
        batch_op.drop_column("gpu_vram_used_mb")
        batch_op.drop_column("gpu_name")
        batch_op.drop_column("cpu_freq_mhz")
        batch_op.drop_column("cpu_per_core")

    with op.batch_alter_table("render_jobs") as batch_op:
        batch_op.drop_column("static_ranges")
        batch_op.drop_column("scheduler_mode")
