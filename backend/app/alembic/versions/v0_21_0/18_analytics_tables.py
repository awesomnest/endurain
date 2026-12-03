"""Create analytics tables for training load, zones, best efforts, and private segments.

Revision ID: f1a2b3c4d5e6
Revises: e95a7c1d4b36
Create Date: 2026-12-02 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f1a2b3c4d5e6"
down_revision: str | None = "e95a7c1d4b36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the analytics tables and their indexes."""
    op.create_table(
        "analytics_athlete_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="Owning user ID",
        ),
        sa.Column(
            "effective_from",
            sa.Date(),
            nullable=False,
            comment="Calendar date from which these athlete settings take effect",
        ),
        sa.Column("max_hr", sa.Integer(), nullable=False, comment="Maximum heart rate in bpm"),
        sa.Column("resting_hr", sa.Integer(), nullable=False, comment="Resting heart rate in bpm"),
        sa.Column("lthr", sa.Integer(), nullable=True, comment="Lactate threshold heart rate in bpm"),
        sa.Column("ftp_watts", sa.Integer(), nullable=True, comment="Functional threshold power in watts"),
        sa.Column(
            "running_threshold_pace_sec_km",
            sa.Integer(),
            nullable=True,
            comment="Running threshold pace in seconds per kilometer",
        ),
        sa.Column("weight_kg", sa.Float(), nullable=True, comment="Athlete body weight in kilograms"),
        sa.Column("hr_zones_json", sa.JSON(), nullable=True, comment="Optional custom heart-rate zone definitions"),
        sa.Column("power_zones_json", sa.JSON(), nullable=True, comment="Optional custom power zone definitions"),
        sa.Column("pace_zones_json", sa.JSON(), nullable=True, comment="Optional custom pace zone definitions"),
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
            server_default="1",
            comment="Optimistic-concurrency counter, surfaced to clients as the ETag",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "effective_from", name="uq_analytics_athlete_settings_user_date"),
    )
    op.create_index("ix_analytics_athlete_settings_id", "analytics_athlete_settings", ["id"])
    op.create_index("ix_analytics_athlete_settings_user_id", "analytics_athlete_settings", ["user_id"])

    op.create_table(
        "analytics_activity_metrics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "activity_id",
            sa.Uuid(),
            sa.ForeignKey("activities.id", ondelete="CASCADE"),
            nullable=False,
            comment="Parent activity ID",
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="Owning user ID",
        ),
        sa.Column("activity_date", sa.Date(), nullable=False, comment="Calendar date of the activity"),
        sa.Column("activity_type", sa.Integer(), nullable=False, comment="Numeric Endurain activity type code"),
        sa.Column(
            "sport_category",
            sa.String(length=32),
            nullable=False,
            comment="Normalized sport category: run, ride, swim, walk, or other",
        ),
        sa.Column(
            "distance_m",
            sa.Float(),
            nullable=False,
            server_default="0",
            comment="Activity distance in meters",
        ),
        sa.Column(
            "moving_time_s",
            sa.Float(),
            nullable=False,
            server_default="0",
            comment="Active moving time in seconds",
        ),
        sa.Column(
            "elevation_gain_m",
            sa.Float(),
            nullable=False,
            server_default="0",
            comment="Total elevation gain in meters",
        ),
        sa.Column("trimp", sa.Float(), nullable=True, comment="Banister TRIMP score"),
        sa.Column("hrss", sa.Float(), nullable=True, comment="Heart Rate Stress Score"),
        sa.Column("pss", sa.Float(), nullable=True, comment="Power Stress Score (TSS)"),
        sa.Column("rtss", sa.Float(), nullable=True, comment="Running Training Stress Score"),
        sa.Column(
            "stress_score",
            sa.Float(),
            nullable=False,
            server_default="0",
            comment="Primary stress score selected across available sensor streams",
        ),
        sa.Column(
            "stress_source",
            sa.String(length=16),
            nullable=False,
            comment="Primary stress score source: power, hr, pace, or duration",
        ),
        sa.Column(
            "intensity_factor",
            sa.Float(),
            nullable=True,
            comment="Intensity factor relative to athlete threshold",
        ),
        sa.Column("hr_zones_seconds", sa.JSON(), nullable=True, comment="Seconds spent in each heart-rate zone"),
        sa.Column("power_zones_seconds", sa.JSON(), nullable=True, comment="Seconds spent in each power zone"),
        sa.Column("pace_zones_seconds", sa.JSON(), nullable=True, comment="Seconds spent in each pace zone"),
        sa.Column(
            "simplified_polyline",
            sa.Text(),
            nullable=True,
            comment="Google-encoded simplified GPS polyline",
        ),
        sa.Column("min_lat", sa.Float(), nullable=True, comment="Minimum track latitude"),
        sa.Column("max_lat", sa.Float(), nullable=True, comment="Maximum track latitude"),
        sa.Column("min_lon", sa.Float(), nullable=True, comment="Minimum track longitude"),
        sa.Column("max_lon", sa.Float(), nullable=True, comment="Maximum track longitude"),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="UTC timestamp when these metrics were computed",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("activity_id", name="uq_analytics_activity_metrics_activity_id"),
    )
    op.create_index("ix_analytics_activity_metrics_id", "analytics_activity_metrics", ["id"])
    op.create_index("ix_analytics_activity_metrics_user_id", "analytics_activity_metrics", ["user_id"])
    op.create_index("ix_analytics_activity_metrics_activity_date", "analytics_activity_metrics", ["activity_date"])

    op.create_table(
        "analytics_best_efforts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "activity_id",
            sa.Uuid(),
            sa.ForeignKey("activities.id", ondelete="CASCADE"),
            nullable=False,
            comment="Parent activity ID",
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="Owning user ID",
        ),
        sa.Column("sport_category", sa.String(length=32), nullable=False, comment="Sport category"),
        sa.Column("effort_key", sa.String(length=32), nullable=False, comment="Effort target key"),
        sa.Column("elapsed_seconds", sa.Float(), nullable=False, comment="Effort duration in seconds"),
        sa.Column(
            "average_power",
            sa.Float(),
            nullable=True,
            comment="Average power in watts during the effort",
        ),
        sa.Column("distance_m", sa.Float(), nullable=False, comment="Effort distance in meters"),
        sa.Column(
            "achieved_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="UTC timestamp when the effort was achieved",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analytics_best_efforts_id", "analytics_best_efforts", ["id"])
    op.create_index("ix_analytics_best_efforts_activity_id", "analytics_best_efforts", ["activity_id"])
    op.create_index("ix_analytics_best_efforts_user_id", "analytics_best_efforts", ["user_id"])
    op.create_index(
        "ix_analytics_best_efforts_user_sport_key",
        "analytics_best_efforts",
        ["user_id", "sport_category", "effort_key"],
    )

    op.create_table(
        "analytics_segments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="Owning user ID",
        ),
        sa.Column("name", sa.String(length=200), nullable=False, comment="Segment name"),
        sa.Column("description", sa.String(length=1000), nullable=True, comment="Optional segment description"),
        sa.Column("sport_category", sa.String(length=32), nullable=False, comment="Sport category"),
        sa.Column(
            "source_activity_id",
            sa.Uuid(),
            sa.ForeignKey("activities.id", ondelete="SET NULL"),
            nullable=True,
            comment="Source activity from which the segment was created",
        ),
        sa.Column("distance_m", sa.Float(), nullable=False, comment="Segment length in meters"),
        sa.Column("elevation_gain_m", sa.Float(), nullable=False, comment="Segment elevation gain in meters"),
        sa.Column("polyline", sa.Text(), nullable=False, comment="Google-encoded GPS polyline"),
        sa.Column("start_lat", sa.Float(), nullable=False, comment="Start latitude"),
        sa.Column("start_lon", sa.Float(), nullable=False, comment="Start longitude"),
        sa.Column("end_lat", sa.Float(), nullable=False, comment="End latitude"),
        sa.Column("end_lon", sa.Float(), nullable=False, comment="End longitude"),
        sa.Column("min_lat", sa.Float(), nullable=False, comment="Bounding box minimum latitude"),
        sa.Column("max_lat", sa.Float(), nullable=False, comment="Bounding box maximum latitude"),
        sa.Column("min_lon", sa.Float(), nullable=False, comment="Bounding box minimum longitude"),
        sa.Column("max_lon", sa.Float(), nullable=False, comment="Bounding box maximum longitude"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="UTC timestamp when the segment was created",
        ),
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
            server_default="1",
            comment="Optimistic-concurrency counter, surfaced to clients as the ETag",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analytics_segments_id", "analytics_segments", ["id"])
    op.create_index("ix_analytics_segments_user_id", "analytics_segments", ["user_id"])

    op.create_table(
        "analytics_segment_efforts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "segment_id",
            sa.Uuid(),
            sa.ForeignKey("analytics_segments.id", ondelete="CASCADE"),
            nullable=False,
            comment="Private segment ID",
        ),
        sa.Column(
            "activity_id",
            sa.Uuid(),
            sa.ForeignKey("activities.id", ondelete="CASCADE"),
            nullable=False,
            comment="Activity ID containing the matched effort",
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="Owning user ID",
        ),
        sa.Column("elapsed_seconds", sa.Float(), nullable=False, comment="Elapsed effort duration in seconds"),
        sa.Column("moving_seconds", sa.Float(), nullable=False, comment="Moving effort duration in seconds"),
        sa.Column("average_hr", sa.Float(), nullable=True, comment="Average heart rate in bpm"),
        sa.Column("average_power", sa.Float(), nullable=True, comment="Average power in watts"),
        sa.Column("average_speed", sa.Float(), nullable=True, comment="Average speed in m/s"),
        sa.Column(
            "achieved_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="UTC timestamp when the segment effort was achieved",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analytics_segment_efforts_id", "analytics_segment_efforts", ["id"])
    op.create_index("ix_analytics_segment_efforts_segment_id", "analytics_segment_efforts", ["segment_id"])
    op.create_index("ix_analytics_segment_efforts_activity_id", "analytics_segment_efforts", ["activity_id"])
    op.create_index("ix_analytics_segment_efforts_user_id", "analytics_segment_efforts", ["user_id"])


def downgrade() -> None:
    """Drop the analytics tables in reverse dependency order."""
    op.drop_index("ix_analytics_segment_efforts_user_id", table_name="analytics_segment_efforts")
    op.drop_index("ix_analytics_segment_efforts_activity_id", table_name="analytics_segment_efforts")
    op.drop_index("ix_analytics_segment_efforts_segment_id", table_name="analytics_segment_efforts")
    op.drop_index("ix_analytics_segment_efforts_id", table_name="analytics_segment_efforts")
    op.drop_table("analytics_segment_efforts")

    op.drop_index("ix_analytics_segments_user_id", table_name="analytics_segments")
    op.drop_index("ix_analytics_segments_id", table_name="analytics_segments")
    op.drop_table("analytics_segments")

    op.drop_index("ix_analytics_best_efforts_user_sport_key", table_name="analytics_best_efforts")
    op.drop_index("ix_analytics_best_efforts_user_id", table_name="analytics_best_efforts")
    op.drop_index("ix_analytics_best_efforts_activity_id", table_name="analytics_best_efforts")
    op.drop_index("ix_analytics_best_efforts_id", table_name="analytics_best_efforts")
    op.drop_table("analytics_best_efforts")

    op.drop_index("ix_analytics_activity_metrics_activity_date", table_name="analytics_activity_metrics")
    op.drop_index("ix_analytics_activity_metrics_user_id", table_name="analytics_activity_metrics")
    op.drop_index("ix_analytics_activity_metrics_id", table_name="analytics_activity_metrics")
    op.drop_table("analytics_activity_metrics")

    op.drop_index("ix_analytics_athlete_settings_user_id", table_name="analytics_athlete_settings")
    op.drop_index("ix_analytics_athlete_settings_id", table_name="analytics_athlete_settings")
    op.drop_table("analytics_athlete_settings")
