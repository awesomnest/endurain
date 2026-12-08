"""SQLAlchemy ORM models for the analytics module."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base


class AthleteSettings(Base):
    """Effective-dated physiological thresholds and training zones for an athlete.

    Attributes:
        id: Primary key, a random UUID.
        user_id: Owning user ID.
        effective_from: Calendar date from which these thresholds apply.
        max_hr: Maximum heart rate in bpm.
        resting_hr: Resting heart rate in bpm.
        lthr: Lactate threshold heart rate in bpm.
        ftp_watts: Functional threshold power in watts.
        running_threshold_pace_sec_km: Running threshold pace in seconds per kilometer.
        weight_kg: Athlete body weight in kilograms.
        hr_zones_json: Optional custom heart-rate zone bounds.
        power_zones_json: Optional custom power zone bounds.
        pace_zones_json: Optional custom pace zone bounds.
        version: Optimistic-concurrency counter surfaced as HTTP ETag.
    """

    __tablename__ = "analytics_athlete_settings"
    __table_args__ = (UniqueConstraint("user_id", "effective_from", name="uq_analytics_athlete_settings_user_date"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Owning user ID",
    )
    effective_from: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        comment="Calendar date from which these athlete settings take effect",
    )
    max_hr: Mapped[int] = mapped_column(Integer, nullable=False, comment="Maximum heart rate in bpm")
    resting_hr: Mapped[int] = mapped_column(Integer, nullable=False, comment="Resting heart rate in bpm")
    lthr: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Lactate threshold heart rate in bpm",
    )
    ftp_watts: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Functional threshold power in watts",
    )
    running_threshold_pace_sec_km: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Running threshold pace in seconds per kilometer",
    )
    weight_kg: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
        comment="Athlete body weight in kilograms",
    )
    hr_zones_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON,
        nullable=True,
        comment="Optional custom heart-rate zone definitions",
    )
    power_zones_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON,
        nullable=True,
        comment="Optional custom power zone definitions",
    )
    pace_zones_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON,
        nullable=True,
        comment="Optional custom pace zone definitions",
    )
    version: Mapped[int] = mapped_column(
        nullable=False,
        default=1,
        server_default="1",
        comment="Optimistic-concurrency counter, surfaced to clients as the ETag",
    )

    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012


class ActivityAnalytics(Base):
    """Derived physiological metrics, zone times, and simplified route for one activity.

    Attributes:
        id: Primary key, a random UUID.
        activity_id: Parent activity ID (unique).
        user_id: Owning user ID.
        activity_date: Calendar date of the activity.
        activity_type: Numeric Endurain activity type code.
        sport_category: Normalized sport category (run, ride, swim, walk, other).
        distance_m: Activity distance in meters.
        moving_time_s: Active moving time in seconds.
        elapsed_time_s: Total elapsed wall-clock time in seconds.
        elevation_gain_m: Elevation gain in meters.
        elevation_loss_m: Elevation loss in meters.
        calories: Estimated energy burned in kilocalories.
        trimp: Banister TRIMP score.
        hrss: Elevate Heart Rate Stress Score.
        pss: Power Stress Score (TSS).
        rtss: Running Training Stress Score.
        stress_score: Selected primary stress score.
        stress_source: Source stream of stress_score (power, hr, pace, duration).
        intensity_factor: Normalized intensity factor relative to threshold.
        hr_zones_seconds: Seconds spent in each HR zone.
        power_zones_seconds: Seconds spent in each power zone.
        pace_zones_seconds: Seconds spent in each pace zone.
        simplified_polyline: Google-encoded simplified GPS polyline.
        min_lat: Minimum latitude of GPS track.
        max_lat: Maximum latitude of GPS track.
        min_lon: Minimum longitude of GPS track.
        max_lon: Maximum longitude of GPS track.
        computed_at: UTC timestamp when analytics were last computed.
    """

    __tablename__ = "analytics_activity_metrics"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4, index=True)
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        comment="Parent activity ID",
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Owning user ID",
    )
    activity_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
        comment="Calendar date of the activity",
    )
    activity_type: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Numeric Endurain activity type code",
    )
    sport_category: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        comment="Normalized sport category: run, ride, swim, walk, or other",
    )
    distance_m: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default="0",
        comment="Activity distance in meters",
    )
    moving_time_s: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default="0",
        comment="Active moving time in seconds",
    )
    elapsed_time_s: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default="0.0",
        comment="Total elapsed wall-clock time in seconds",
    )
    elevation_gain_m: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default="0",
        comment="Total elevation gain in meters",
    )
    elevation_loss_m: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default="0.0",
        comment="Total elevation loss in meters",
    )
    calories: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default="0.0",
        comment="Estimated energy burned in kilocalories",
    )
    trimp: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Banister TRIMP score")
    hrss: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Heart Rate Stress Score")
    pss: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Power Stress Score (TSS)")
    rtss: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Running Training Stress Score")
    stress_score: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default="0",
        comment="Primary stress score selected across available sensor streams",
    )
    stress_source: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        comment="Primary stress score source: power, hr, pace, or duration",
    )
    intensity_factor: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
        comment="Intensity factor relative to athlete threshold",
    )
    hr_zones_seconds: Mapped[list[float] | None] = mapped_column(
        JSON,
        nullable=True,
        comment="Seconds spent in each heart-rate zone",
    )
    power_zones_seconds: Mapped[list[float] | None] = mapped_column(
        JSON,
        nullable=True,
        comment="Seconds spent in each power zone",
    )
    pace_zones_seconds: Mapped[list[float] | None] = mapped_column(
        JSON,
        nullable=True,
        comment="Seconds spent in each pace zone",
    )
    simplified_polyline: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Google-encoded simplified GPS polyline",
    )
    min_lat: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Minimum track latitude")
    max_lat: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Maximum track latitude")
    min_lon: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Minimum track longitude")
    max_lon: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Maximum track longitude")
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="UTC timestamp when these metrics were computed",
    )


class BestEffort(Base):
    """Best distance or peak power effort extracted from an activity.

    Attributes:
        id: Primary key, a random UUID.
        activity_id: Parent activity ID.
        user_id: Owning user ID.
        sport_category: Sport category (run, ride, etc.).
        effort_key: Effort identifier (e.g., 5k, 10k, power_20m).
        elapsed_seconds: Elapsed duration of the effort in seconds.
        average_power: Average power in watts over the effort window, if available.
        distance_m: Distance covered by the effort in meters.
        achieved_at: UTC timestamp when the effort was achieved.
    """

    __tablename__ = "analytics_best_efforts"
    __table_args__ = (Index("ix_analytics_best_efforts_user_sport_key", "user_id", "sport_category", "effort_key"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4, index=True)
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Parent activity ID",
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Owning user ID",
    )
    sport_category: Mapped[str] = mapped_column(String(32), nullable=False, comment="Sport category")
    effort_key: Mapped[str] = mapped_column(String(32), nullable=False, comment="Effort target key")
    elapsed_seconds: Mapped[float] = mapped_column(Float, nullable=False, comment="Effort duration in seconds")
    average_power: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
        comment="Average power in watts during the effort",
    )
    distance_m: Mapped[float] = mapped_column(Float, nullable=False, comment="Effort distance in meters")
    achieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="UTC timestamp when the effort was achieved",
    )


class PrivateSegment(Base):
    """User-defined private GPS segment carved from an activity track.

    Attributes:
        id: Primary key, a random UUID.
        user_id: Owning user ID.
        name: Human-readable segment name.
        description: Optional segment notes.
        sport_category: Sport category the segment applies to.
        source_activity_id: Activity the segment was originally carved from.
        distance_m: Segment distance in meters.
        elevation_gain_m: Segment elevation gain in meters.
        polyline: Google-encoded GPS polyline of the segment.
        start_lat: Starting latitude.
        start_lon: Starting longitude.
        end_lat: Ending latitude.
        end_lon: Ending longitude.
        min_lat: Minimum bounding latitude.
        max_lat: Maximum bounding latitude.
        min_lon: Minimum bounding longitude.
        max_lon: Maximum bounding longitude.
        created_at: UTC creation timestamp.
        version: Optimistic-concurrency counter surfaced as HTTP ETag.
    """

    __tablename__ = "analytics_segments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Owning user ID",
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, comment="Segment name")
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True, comment="Optional segment description")
    sport_category: Mapped[str] = mapped_column(String(32), nullable=False, comment="Sport category")
    source_activity_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("activities.id", ondelete="SET NULL"),
        nullable=True,
        comment="Source activity from which the segment was created",
    )
    distance_m: Mapped[float] = mapped_column(Float, nullable=False, comment="Segment length in meters")
    elevation_gain_m: Mapped[float] = mapped_column(Float, nullable=False, comment="Segment elevation gain in meters")
    polyline: Mapped[str] = mapped_column(Text, nullable=False, comment="Google-encoded GPS polyline")
    start_lat: Mapped[float] = mapped_column(Float, nullable=False, comment="Start latitude")
    start_lon: Mapped[float] = mapped_column(Float, nullable=False, comment="Start longitude")
    end_lat: Mapped[float] = mapped_column(Float, nullable=False, comment="End latitude")
    end_lon: Mapped[float] = mapped_column(Float, nullable=False, comment="End longitude")
    min_lat: Mapped[float] = mapped_column(Float, nullable=False, comment="Bounding box minimum latitude")
    max_lat: Mapped[float] = mapped_column(Float, nullable=False, comment="Bounding box maximum latitude")
    min_lon: Mapped[float] = mapped_column(Float, nullable=False, comment="Bounding box minimum longitude")
    max_lon: Mapped[float] = mapped_column(Float, nullable=False, comment="Bounding box maximum longitude")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="UTC timestamp when the segment was created",
    )
    version: Mapped[int] = mapped_column(
        nullable=False,
        default=1,
        server_default="1",
        comment="Optimistic-concurrency counter, surfaced to clients as the ETag",
    )

    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012


class SegmentEffort(Base):
    """Matched traversal of a private segment within an activity.

    Attributes:
        id: Primary key, a random UUID.
        segment_id: Matched private segment ID.
        activity_id: Activity containing the traversal.
        user_id: Owning user ID.
        elapsed_seconds: Total elapsed traversal time in seconds.
        moving_seconds: Moving traversal time in seconds.
        average_hr: Average heart rate in bpm during the traversal.
        average_power: Average power in watts during the traversal.
        average_speed: Average speed in m/s during the traversal.
        achieved_at: UTC timestamp when the traversal occurred.
    """

    __tablename__ = "analytics_segment_efforts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4, index=True)
    segment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analytics_segments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Private segment ID",
    )
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Activity ID containing the matched effort",
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Owning user ID",
    )
    elapsed_seconds: Mapped[float] = mapped_column(Float, nullable=False, comment="Elapsed effort duration in seconds")
    moving_seconds: Mapped[float] = mapped_column(Float, nullable=False, comment="Moving effort duration in seconds")
    average_hr: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Average heart rate in bpm")
    average_power: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Average power in watts")
    average_speed: Mapped[float | None] = mapped_column(Float, nullable=True, comment="Average speed in m/s")
    achieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="UTC timestamp when the segment effort was achieved",
    )
