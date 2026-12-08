"""Add elapsed_time_s, elevation_loss_m, and calories columns to analytics_activity_metrics.

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-12-08 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c9d0e1f2a3b4"
down_revision: str | None = "b8c9d0e1f2a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE_NAME = "analytics_activity_metrics"


def upgrade() -> None:
    """Add progression metric columns and backfill existing rows from ``activities``."""
    op.add_column(
        _TABLE_NAME,
        sa.Column(
            "elapsed_time_s",
            sa.Float(),
            nullable=False,
            server_default="0.0",
            comment="Total elapsed wall-clock time in seconds",
        ),
    )
    op.add_column(
        _TABLE_NAME,
        sa.Column(
            "elevation_loss_m",
            sa.Float(),
            nullable=False,
            server_default="0.0",
            comment="Total elevation loss in meters",
        ),
    )
    op.add_column(
        _TABLE_NAME,
        sa.Column(
            "calories",
            sa.Float(),
            nullable=False,
            server_default="0.0",
            comment="Estimated energy burned in kilocalories",
        ),
    )

    op.execute(
        sa.text(
            """
            UPDATE analytics_activity_metrics
            SET
                elapsed_time_s = COALESCE(
                    (
                        SELECT CASE
                            WHEN a.total_elapsed_time > 0 THEN CAST(a.total_elapsed_time AS FLOAT)
                            ELSE 0.0
                        END
                        FROM activities a
                        WHERE a.id = analytics_activity_metrics.activity_id
                    ),
                    0.0
                ),
                elevation_loss_m = COALESCE(
                    (
                        SELECT CASE
                            WHEN a.elevation_loss > 0 THEN CAST(a.elevation_loss AS FLOAT)
                            ELSE 0.0
                        END
                        FROM activities a
                        WHERE a.id = analytics_activity_metrics.activity_id
                    ),
                    0.0
                ),
                calories = COALESCE(
                    (
                        SELECT CASE
                            WHEN a.calories > 0 THEN CAST(a.calories AS FLOAT)
                            ELSE 0.0
                        END
                        FROM activities a
                        WHERE a.id = analytics_activity_metrics.activity_id
                    ),
                    0.0
                )
            """
        )
    )


def downgrade() -> None:
    """Drop the added progression metric columns from ``analytics_activity_metrics``."""
    op.drop_column(_TABLE_NAME, "calories")
    op.drop_column(_TABLE_NAME, "elevation_loss_m")
    op.drop_column(_TABLE_NAME, "elapsed_time_s")
