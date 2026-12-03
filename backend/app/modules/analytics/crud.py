"""Persistence layer (CRUD) for the analytics module.

Executes all SQL statements against the ``analytics_*`` tables, stages writes with ``flush()``
only (never committing or rolling back), and returns Pydantic DTOs via ``serializers``.
"""

import uuid
from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import core.database as core_database
import core.etag as core_etag
import core.exceptions as core_exceptions
import core.pagination as core_pagination
import modules.analytics.computation as analytics_computation
import modules.analytics.constants as analytics_constants
import modules.analytics.models as analytics_models
import modules.analytics.schema as analytics_schema
import modules.analytics.serializers as analytics_serializers

_UNIQUE_SETTINGS_CONSTRAINT = "uq_analytics_athlete_settings_user_date"


def _is_duplicate_settings(err: IntegrityError) -> bool:
    """Return whether an IntegrityError came from the unique (user_id, effective_from) constraint.

    Args:
        err: The IntegrityError raised during flush.

    Returns:
        True for duplicate effective_from per user; False otherwise.
    """
    constraint = core_database.violated_constraint(err)
    if constraint is not None:
        return constraint == _UNIQUE_SETTINGS_CONSTRAINT
    return "unique" in str(err.orig).lower()


def _serialize_zones(zones: list[analytics_schema.ZoneBound] | None) -> list[dict[str, Any]] | None:
    """Serialize optional ZoneBound models to JSON-compatible dictionaries.

    Args:
        zones: List of ZoneBound schemas or None.

    Returns:
        List of plain dicts or None.
    """
    if zones is None:
        return None
    return [zone.model_dump() for zone in zones]


# --- AthleteSettings -------------------------------------------------------------------------


def list_athlete_settings(
    user_id: uuid.UUID,
    db: Session,
    *,
    page_number: int = 1,
    num_records: int = core_pagination.DEFAULT_NUM_RECORDS,
) -> list[analytics_schema.AthleteSettingsRead]:
    """List one page of athlete settings for a user, most recent effective date first.

    Args:
        user_id: Owning user ID.
        db: Database session.
        page_number: 1-based page number.
        num_records: Page size.

    Returns:
        Serialized athlete settings records for this page.
    """
    stmt = (
        select(analytics_models.AthleteSettings)
        .where(analytics_models.AthleteSettings.user_id == user_id)
        .order_by(
            analytics_models.AthleteSettings.effective_from.desc(),
            analytics_models.AthleteSettings.id.desc(),
        )
        .offset((page_number - 1) * num_records)
        .limit(num_records)
    )
    return [analytics_serializers.to_athlete_settings_read(row) for row in db.scalars(stmt).all()]


def list_all_athlete_settings(user_id: uuid.UUID, db: Session) -> list[analytics_schema.AthleteSettingsRead]:
    """Return every athlete settings record for a user, ordered by effective_from ascending.

    Args:
        user_id: Owning user ID.
        db: Database session.

    Returns:
        All athlete settings DTOs for the user.
    """
    stmt = (
        select(analytics_models.AthleteSettings)
        .where(analytics_models.AthleteSettings.user_id == user_id)
        .order_by(analytics_models.AthleteSettings.effective_from.asc())
    )
    return [analytics_serializers.to_athlete_settings_read(row) for row in db.scalars(stmt).all()]


def count_athlete_settings(user_id: uuid.UUID, db: Session) -> int:
    """Count athlete settings records owned by a user.

    Args:
        user_id: Owning user ID.
        db: Database session.

    Returns:
        Total row count.
    """
    stmt = (
        select(func.count())
        .select_from(analytics_models.AthleteSettings)
        .where(analytics_models.AthleteSettings.user_id == user_id)
    )
    return int(db.scalar(stmt) or 0)


def get_athlete_settings(
    settings_id: uuid.UUID,
    user_id: uuid.UUID,
    db: Session,
) -> analytics_schema.AthleteSettingsRead | None:
    """Retrieve one athlete settings record owned by ``user_id``.

    Args:
        settings_id: Settings record ID.
        user_id: Owning user ID.
        db: Database session.

    Returns:
        Serialized DTO, or None when not found.
    """
    stmt = select(analytics_models.AthleteSettings).where(
        analytics_models.AthleteSettings.id == settings_id,
        analytics_models.AthleteSettings.user_id == user_id,
    )
    row = db.scalars(stmt).first()
    return analytics_serializers.to_athlete_settings_read(row) if row is not None else None


def athlete_settings_exists(settings_id: uuid.UUID, user_id: uuid.UUID, db: Session) -> bool:
    """Check whether an athlete settings record exists for ``user_id``.

    Args:
        settings_id: Settings record ID.
        user_id: Owning user ID.
        db: Database session.

    Returns:
        True when the row exists.
    """
    stmt = select(analytics_models.AthleteSettings.id).where(
        analytics_models.AthleteSettings.id == settings_id,
        analytics_models.AthleteSettings.user_id == user_id,
    )
    return db.scalar(stmt) is not None


def create_athlete_settings(
    user_id: uuid.UUID,
    payload: analytics_schema.AthleteSettingsCreate,
    db: Session,
) -> analytics_schema.AthleteSettingsRead:
    """Stage creation of an effective-dated athlete settings record.

    Args:
        user_id: Owning user ID.
        payload: Validated athlete settings payload.
        db: Database session.

    Returns:
        The newly staged DTO.

    Raises:
        ConflictError: When settings already exist for ``(user_id, effective_from)``.
    """
    existing = db.scalar(
        select(analytics_models.AthleteSettings.id).where(
            analytics_models.AthleteSettings.user_id == user_id,
            analytics_models.AthleteSettings.effective_from == payload.effective_from,
        )
    )
    if existing is not None:
        raise core_exceptions.ConflictError("Athlete settings already exist for that effective_from date")

    row = analytics_models.AthleteSettings(
        user_id=user_id,
        effective_from=payload.effective_from,
        max_hr=payload.max_hr,
        resting_hr=payload.resting_hr,
        lthr=payload.lthr,
        ftp_watts=payload.ftp_watts,
        running_threshold_pace_sec_km=payload.running_threshold_pace_sec_km,
        weight_kg=payload.weight_kg,
        hr_zones_json=_serialize_zones(payload.hr_zones_json),
        power_zones_json=_serialize_zones(payload.power_zones_json),
        pace_zones_json=_serialize_zones(payload.pace_zones_json),
    )
    try:
        db.add(row)
        db.flush()
        db.refresh(row)
    except IntegrityError as err:
        if _is_duplicate_settings(err):
            raise core_exceptions.ConflictError("Athlete settings already exist for that effective_from date") from err
        raise

    return analytics_serializers.to_athlete_settings_read(row)


def update_athlete_settings(
    settings_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: analytics_schema.AthleteSettingsUpdate,
    db: Session,
    *,
    if_match: str,
) -> analytics_schema.AthleteSettingsRead:
    """Stage full replacement of an athlete settings record with optimistic concurrency.

    Args:
        settings_id: Settings record ID to replace.
        user_id: Owning user ID.
        payload: Replacement fields.
        db: Database session.
        if_match: Required HTTP ``If-Match`` ETag header value.

    Returns:
        The updated DTO with incremented version.

    Raises:
        NotFoundError: When the settings record does not exist for ``user_id``.
        PreconditionFailedError: When ``if_match`` does not match the current row version.
        ConflictError: When the new ``effective_from`` collides with another record.
    """
    stmt = select(analytics_models.AthleteSettings).where(
        analytics_models.AthleteSettings.id == settings_id,
        analytics_models.AthleteSettings.user_id == user_id,
    )
    row = db.scalars(stmt).first()
    if row is None:
        raise core_exceptions.NotFoundError("Athlete settings not found")

    core_etag.require_if_match(if_match, row.version, "athlete settings")

    row.effective_from = payload.effective_from
    row.max_hr = payload.max_hr
    row.resting_hr = payload.resting_hr
    row.lthr = payload.lthr
    row.ftp_watts = payload.ftp_watts
    row.running_threshold_pace_sec_km = payload.running_threshold_pace_sec_km
    row.weight_kg = payload.weight_kg
    row.hr_zones_json = _serialize_zones(payload.hr_zones_json)
    row.power_zones_json = _serialize_zones(payload.power_zones_json)
    row.pace_zones_json = _serialize_zones(payload.pace_zones_json)

    try:
        db.flush()
        db.refresh(row)
    except IntegrityError as err:
        if _is_duplicate_settings(err):
            raise core_exceptions.ConflictError("Athlete settings already exist for that effective_from date") from err
        raise

    return analytics_serializers.to_athlete_settings_read(row)


def delete_athlete_settings(settings_id: uuid.UUID, user_id: uuid.UUID, db: Session) -> None:
    """Stage deletion of an athlete settings record.

    Args:
        settings_id: Settings record ID.
        user_id: Owning user ID.
        db: Database session.

    Raises:
        NotFoundError: When no matching record exists for ``user_id``.
    """
    stmt = (
        delete(analytics_models.AthleteSettings)
        .where(
            analytics_models.AthleteSettings.id == settings_id,
            analytics_models.AthleteSettings.user_id == user_id,
        )
        .returning(analytics_models.AthleteSettings.id)
    )
    if db.execute(stmt).scalar_one_or_none() is None:
        raise core_exceptions.NotFoundError("Athlete settings not found")
    db.flush()


# --- ActivityAnalytics -----------------------------------------------------------------------


def get_activity_analytics_by_activity_id(
    activity_id: uuid.UUID,
    db: Session,
) -> analytics_schema.ActivityAnalyticsRead | None:
    """Fetch stored analytics metrics for one activity.

    Args:
        activity_id: Activity ID.
        db: Database session.

    Returns:
        Serialized metrics DTO, or None if not yet computed.
    """
    stmt = select(analytics_models.ActivityAnalytics).where(
        analytics_models.ActivityAnalytics.activity_id == activity_id
    )
    row = db.scalars(stmt).first()
    return analytics_serializers.to_activity_analytics_read(row) if row is not None else None


def upsert_activity_analytics(
    metrics: dict[str, Any],
    db: Session,
) -> analytics_schema.ActivityAnalyticsRead:
    """Insert or update analytics metrics for one activity.

    Args:
        metrics: Column mapping matching :class:`ActivityAnalytics` attributes.
        db: Database session.

    Returns:
        The persisted DTO.
    """
    activity_id: uuid.UUID = metrics["activity_id"]
    stmt = select(analytics_models.ActivityAnalytics).where(
        analytics_models.ActivityAnalytics.activity_id == activity_id
    )
    row = db.scalars(stmt).first()
    if row is None:
        row = analytics_models.ActivityAnalytics(**metrics)
        db.add(row)
    else:
        for key, value in metrics.items():
            if key not in {"id", "activity_id"}:
                setattr(row, key, value)
    db.flush()
    db.refresh(row)
    return analytics_serializers.to_activity_analytics_read(row)


def list_activity_analytics(
    user_id: uuid.UUID,
    db: Session,
    *,
    sport_category: analytics_constants.SportCategory | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    require_polyline: bool = False,
    min_lat: float | None = None,
    max_lat: float | None = None,
    min_lon: float | None = None,
    max_lon: float | None = None,
) -> list[analytics_schema.ActivityAnalyticsRead]:
    """Query a user's stored activity analytics rows with optional sport, date, and bbox filters.

    Args:
        user_id: Owning user ID.
        db: Database session.
        sport_category: Optional sport category filter.
        start_date: Optional inclusive lower date bound.
        end_date: Optional inclusive upper date bound.
        require_polyline: When True, keep only rows with a non-empty simplified polyline.
        min_lat: Optional viewport minimum latitude.
        max_lat: Optional viewport maximum latitude.
        min_lon: Optional viewport minimum longitude.
        max_lon: Optional viewport maximum longitude.

    Returns:
        Ordered list of matching :class:`ActivityAnalyticsRead` DTOs.
    """
    model = analytics_models.ActivityAnalytics
    stmt = select(model).where(model.user_id == user_id)
    if sport_category is not None:
        stmt = stmt.where(model.sport_category == sport_category.value)
    if start_date is not None:
        stmt = stmt.where(model.activity_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(model.activity_date <= end_date)
    if require_polyline:
        stmt = stmt.where(model.simplified_polyline.is_not(None), model.simplified_polyline != "")
    if min_lat is not None:
        stmt = stmt.where(model.max_lat >= min_lat)
    if max_lat is not None:
        stmt = stmt.where(model.min_lat <= max_lat)
    if min_lon is not None:
        stmt = stmt.where(model.max_lon >= min_lon)
    if max_lon is not None:
        stmt = stmt.where(model.min_lon <= max_lon)

    stmt = stmt.order_by(model.activity_date.asc(), model.id.asc())
    return [analytics_serializers.to_activity_analytics_read(row) for row in db.scalars(stmt).all()]


def delete_activity_analytics_rows(activity_id: uuid.UUID, db: Session) -> None:
    """Stage deletion of all analytics rows derived from ``activity_id``.

    Args:
        activity_id: Activity ID whose derived analytics rows should be removed.
        db: Database session.
    """
    db.execute(delete(analytics_models.SegmentEffort).where(analytics_models.SegmentEffort.activity_id == activity_id))
    db.execute(delete(analytics_models.BestEffort).where(analytics_models.BestEffort.activity_id == activity_id))
    db.execute(
        delete(analytics_models.ActivityAnalytics).where(analytics_models.ActivityAnalytics.activity_id == activity_id)
    )
    db.flush()


# --- BestEfforts -----------------------------------------------------------------------------


def replace_activity_best_efforts(
    activity_id: uuid.UUID,
    user_id: uuid.UUID,
    candidates: Sequence[analytics_computation.BestEffortCandidate],
    db: Session,
) -> list[analytics_schema.BestEffortRead]:
    """Idempotently replace all best-effort rows for one activity.

    Args:
        activity_id: Activity ID.
        user_id: Owning user ID.
        candidates: Newly extracted best-effort candidates.
        db: Database session.

    Returns:
        List of persisted :class:`BestEffortRead` DTOs.
    """
    db.execute(delete(analytics_models.BestEffort).where(analytics_models.BestEffort.activity_id == activity_id))
    rows: list[analytics_models.BestEffort] = []
    for candidate in candidates:
        row = analytics_models.BestEffort(
            activity_id=activity_id,
            user_id=user_id,
            sport_category=candidate.sport_category.value,
            effort_key=candidate.effort_key,
            elapsed_seconds=candidate.elapsed_seconds,
            average_power=candidate.average_power,
            distance_m=candidate.distance_m,
            achieved_at=candidate.achieved_at,
        )
        db.add(row)
        rows.append(row)
    db.flush()
    return [analytics_serializers.to_best_effort_read(row) for row in rows]


def list_best_efforts(
    user_id: uuid.UUID,
    db: Session,
    *,
    sport_category: analytics_constants.SportCategory | None = None,
) -> list[analytics_schema.BestEffortRead]:
    """List all best-effort rows for a user, optionally filtered by sport category.

    Args:
        user_id: Owning user ID.
        db: Database session.
        sport_category: Optional sport category filter.

    Returns:
        All matching :class:`BestEffortRead` DTOs.
    """
    model = analytics_models.BestEffort
    stmt = select(model).where(model.user_id == user_id)
    if sport_category is not None:
        stmt = stmt.where(model.sport_category == sport_category.value)
    stmt = stmt.order_by(model.sport_category.asc(), model.effort_key.asc(), model.achieved_at.desc())
    return [analytics_serializers.to_best_effort_read(row) for row in db.scalars(stmt).all()]


# --- PrivateSegments & SegmentEfforts --------------------------------------------------------


def list_segments(
    user_id: uuid.UUID,
    db: Session,
    *,
    page_number: int = 1,
    num_records: int = core_pagination.DEFAULT_NUM_RECORDS,
) -> list[analytics_schema.PrivateSegmentRead]:
    """List one page of private segments owned by a user.

    Args:
        user_id: Owning user ID.
        db: Database session.
        page_number: 1-based page number.
        num_records: Page size.

    Returns:
        Serialized segments on this page.
    """
    model = analytics_models.PrivateSegment
    stmt = (
        select(model)
        .where(model.user_id == user_id)
        .order_by(model.created_at.desc(), model.id.desc())
        .offset((page_number - 1) * num_records)
        .limit(num_records)
    )
    return [analytics_serializers.to_private_segment_read(row) for row in db.scalars(stmt).all()]


def list_all_segments(
    user_id: uuid.UUID,
    db: Session,
    *,
    sport_category: analytics_constants.SportCategory | None = None,
) -> list[analytics_schema.PrivateSegmentRead]:
    """Return every private segment owned by ``user_id``, optionally filtered by sport.

    Args:
        user_id: Owning user ID.
        db: Database session.
        sport_category: Optional sport category filter.

    Returns:
        All matching segments.
    """
    model = analytics_models.PrivateSegment
    stmt = select(model).where(model.user_id == user_id)
    if sport_category is not None:
        stmt = stmt.where(model.sport_category == sport_category.value)
    stmt = stmt.order_by(model.created_at.desc(), model.id.desc())
    return [analytics_serializers.to_private_segment_read(row) for row in db.scalars(stmt).all()]


def count_segments(user_id: uuid.UUID, db: Session) -> int:
    """Count private segments owned by ``user_id``.

    Args:
        user_id: Owning user ID.
        db: Database session.

    Returns:
        Total segment count.
    """
    stmt = (
        select(func.count())
        .select_from(analytics_models.PrivateSegment)
        .where(analytics_models.PrivateSegment.user_id == user_id)
    )
    return int(db.scalar(stmt) or 0)


def get_segment(
    segment_id: uuid.UUID,
    user_id: uuid.UUID,
    db: Session,
) -> analytics_schema.PrivateSegmentRead | None:
    """Retrieve one private segment owned by ``user_id``.

    Args:
        segment_id: Segment ID.
        user_id: Owning user ID.
        db: Database session.

    Returns:
        Serialized segment DTO, or None when not found.
    """
    stmt = select(analytics_models.PrivateSegment).where(
        analytics_models.PrivateSegment.id == segment_id,
        analytics_models.PrivateSegment.user_id == user_id,
    )
    row = db.scalars(stmt).first()
    return analytics_serializers.to_private_segment_read(row) if row is not None else None


def create_segment(
    segment_data: dict[str, Any],
    db: Session,
) -> analytics_schema.PrivateSegmentRead:
    """Stage creation of a private segment.

    Args:
        segment_data: Column dictionary for :class:`PrivateSegment`.
        db: Database session.

    Returns:
        The newly staged :class:`PrivateSegmentRead` DTO.
    """
    row = analytics_models.PrivateSegment(**segment_data)
    db.add(row)
    db.flush()
    db.refresh(row)
    return analytics_serializers.to_private_segment_read(row)


def delete_segment(segment_id: uuid.UUID, user_id: uuid.UUID, db: Session) -> None:
    """Stage deletion of a private segment and its efforts.

    Args:
        segment_id: Segment ID.
        user_id: Owning user ID.
        db: Database session.

    Raises:
        NotFoundError: When the segment does not exist for ``user_id``.
    """
    db.execute(delete(analytics_models.SegmentEffort).where(analytics_models.SegmentEffort.segment_id == segment_id))
    stmt = (
        delete(analytics_models.PrivateSegment)
        .where(
            analytics_models.PrivateSegment.id == segment_id,
            analytics_models.PrivateSegment.user_id == user_id,
        )
        .returning(analytics_models.PrivateSegment.id)
    )
    if db.execute(stmt).scalar_one_or_none() is None:
        raise core_exceptions.NotFoundError("Segment not found")
    db.flush()


def replace_activity_segment_efforts(
    activity_id: uuid.UUID,
    user_id: uuid.UUID,
    efforts: Sequence[tuple[uuid.UUID, analytics_computation.SegmentMatchResult, datetime]],
    db: Session,
) -> list[analytics_schema.SegmentEffortRead]:
    """Idempotently replace all segment efforts matched on one activity.

    Args:
        activity_id: Activity ID.
        user_id: Owning user ID.
        efforts: Sequence of ``(segment_id, match_result, achieved_at)`` tuples.
        db: Database session.

    Returns:
        Persisted segment effort DTOs.
    """
    db.execute(delete(analytics_models.SegmentEffort).where(analytics_models.SegmentEffort.activity_id == activity_id))
    rows: list[analytics_models.SegmentEffort] = []
    for segment_id, match, achieved_at in efforts:
        row = analytics_models.SegmentEffort(
            segment_id=segment_id,
            activity_id=activity_id,
            user_id=user_id,
            elapsed_seconds=match.elapsed_seconds,
            moving_seconds=match.moving_seconds,
            average_hr=match.average_hr,
            average_power=match.average_power,
            average_speed=match.average_speed,
            achieved_at=achieved_at,
        )
        db.add(row)
        rows.append(row)
    db.flush()
    return [analytics_serializers.to_segment_effort_read(row) for row in rows]


def replace_segment_efforts_for_segment(
    segment_id: uuid.UUID,
    user_id: uuid.UUID,
    efforts: Sequence[tuple[uuid.UUID, analytics_computation.SegmentMatchResult, datetime]],
    db: Session,
) -> list[analytics_schema.SegmentEffortRead]:
    """Idempotently replace all matched efforts for one private segment.

    Args:
        segment_id: Segment ID.
        user_id: Owning user ID.
        efforts: Sequence of ``(activity_id, match_result, achieved_at)`` tuples.
        db: Database session.

    Returns:
        Persisted segment effort DTOs.
    """
    db.execute(delete(analytics_models.SegmentEffort).where(analytics_models.SegmentEffort.segment_id == segment_id))
    rows: list[analytics_models.SegmentEffort] = []
    for activity_id, match, achieved_at in efforts:
        row = analytics_models.SegmentEffort(
            segment_id=segment_id,
            activity_id=activity_id,
            user_id=user_id,
            elapsed_seconds=match.elapsed_seconds,
            moving_seconds=match.moving_seconds,
            average_hr=match.average_hr,
            average_power=match.average_power,
            average_speed=match.average_speed,
            achieved_at=achieved_at,
        )
        db.add(row)
        rows.append(row)
    db.flush()
    return [analytics_serializers.to_segment_effort_read(row) for row in rows]


def list_segment_efforts(
    segment_id: uuid.UUID,
    user_id: uuid.UUID,
    db: Session,
    *,
    page_number: int = 1,
    num_records: int = core_pagination.DEFAULT_NUM_RECORDS,
) -> list[analytics_schema.SegmentEffortRead]:
    """List one page of efforts for a private segment, fastest elapsed time first.

    Args:
        segment_id: Segment ID.
        user_id: Owning user ID.
        db: Database session.
        page_number: 1-based page number.
        num_records: Page size.

    Returns:
        Ordered segment effort DTOs for this page.
    """
    model = analytics_models.SegmentEffort
    stmt = (
        select(model)
        .where(model.segment_id == segment_id, model.user_id == user_id)
        .order_by(model.elapsed_seconds.asc(), model.achieved_at.asc())
        .offset((page_number - 1) * num_records)
        .limit(num_records)
    )
    return [analytics_serializers.to_segment_effort_read(row) for row in db.scalars(stmt).all()]


def count_segment_efforts(segment_id: uuid.UUID, user_id: uuid.UUID, db: Session) -> int:
    """Count efforts matched for a private segment.

    Args:
        segment_id: Segment ID.
        user_id: Owning user ID.
        db: Database session.

    Returns:
        Total effort count.
    """
    stmt = (
        select(func.count())
        .select_from(analytics_models.SegmentEffort)
        .where(
            analytics_models.SegmentEffort.segment_id == segment_id,
            analytics_models.SegmentEffort.user_id == user_id,
        )
    )
    return int(db.scalar(stmt) or 0)
