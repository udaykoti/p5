"""Phase 7 migration extending ml_predictions with actual_time, model_version, and created_at.

Revision ID: 0005_phase7_ml_predictions
Revises: 0004_phase5_scheduling_and_metrics
Create Date: 2026-12-30 06:38:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0005_phase7_ml_predictions"
down_revision: str | None = "0004_phase5_scheduling_and_metrics"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("ml_predictions") as batch_op:
        batch_op.add_column(sa.Column("actual_time", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("model_version", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("ml_predictions") as batch_op:
        batch_op.drop_column("created_at")
        batch_op.drop_column("model_version")
        batch_op.drop_column("actual_time")
