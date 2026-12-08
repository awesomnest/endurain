"""Application service layer and transaction owner for the analytics module.

Reads activities and streams strictly through ``activity.integration_service`` and
``activity_streams.integration_service`` and never imports ORM models directly.
"""

import math
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

import core.etag as core_etag
import core.exceptions as core_exceptions
import core.logger as core_logger
import core.pagination as core_pagination
import modules.activities.activity.integration_service as activity_integration
import modules.activities.activity.schema as activity_schema
import modules.activities.activity_streams.constants as activity_streams_constants
import modules.activities.activity_streams.integration_service as activity_streams_integration
import modules.analytics.computation as analytics_computation
import modules.analytics.constants as analytics_constants
import modules.analytics.crud as analytics_crud
import modules.analytics.schema as analytics_schema

logger = core_logger.get_logger(__name__)

_HR_ZONE_LABELS: tuple[str, ...] = ("Recovery", "Endurance", "Tempo", "Threshold", "VO2 Max")
_POWER_ZONE_LABELS: tuple[str, ...] = (
    "Active Recovery",
    "Endurance",
    "Tempo",
    "Lactate Threshold",
    "VO2 Max",
    "Anaerobic Capacity",
    "Neuromuscular",
)
_PACE_ZONE_LABELS: tuple[str, ...] = ("Easy", "Aerobic", "Tempo", "Threshold", "Interval")


def _sport_filter_to_category(
    sport_filter: analytics_constants.SportCategoryFilter,
) -> analytics_constants.SportCategory | None:
    """Convert an API sport filter into a concrete SportCategory or None for ``all``.

    Args:
        sport_filter: Requested sport category filter.

    Returns:
        Concrete SportCategory, or None when ``all``.
    """
    if sport_filter == analytics_constants.SportCategoryFilter.ALL:
        return None
    return analytics_constants.SportCategory(sport_filter.value)


def _activity_date(activity: activity_schema.ActivityRead) -> date:
    """Derive the calendar date for an activity.

    Args:
        activity: Activity read DTO.

    Returns:
        The activity's start date, or UTC today if start_time is absent.
    """
    if activity.start_time is not None:
        return activity.start_time.date()
    return datetime.now(UTC).date()


def _activity_timestamp(activity: activity_schema.ActivityRead) -> datetime:
    """Derive a timezone-aware UTC timestamp for an activity.

    Args:
        activity: Activity read DTO.

    Returns:
        The activity's start_time in UTC, or current UTC time if absent.
    """
    if activity.start_time is not None:
        if activity.start_time.tzinfo is not None:
            return activity.start_time
        return activity.start_time.replace(tzinfo=UTC)
    return datetime.now(UTC)


def _non_negative_float(value: Any) -> float:
    """Convert an optional numeric or Decimal value to a finite non-negative float.

    Args:
        value: Raw attribute value (``None``, ``int``, ``float``, or ``Decimal``).

    Returns:
        Finite non-negative float, or ``0.0`` when absent, non-finite, or negative.
    """
    if value is None or isinstance(value, bool):
        return 0.0
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0.0:
        return 0.0
    return numeric


def _activity_moving_time_s(activity: activity_schema.ActivityRead) -> float:
    """Resolve active moving time in seconds for an activity.

    Args:
        activity: Activity read DTO.

    Returns:
        Non-negative moving time in seconds.
    """
    if activity.total_timer_time is not None and activity.total_timer_time > 0:
        return float(activity.total_timer_time)
    if activity.total_elapsed_time is not None and activity.total_elapsed_time > 0:
        return float(activity.total_elapsed_time)
    return 0.0


def _load_stream_waypoints(
    activity_id: uuid.UUID,
    stream_type: int,
    db: Session,
) -> list[dict[str, Any]]:
    """Fetch raw waypoints for one stream type via the streams integration surface.

    Args:
        activity_id: Activity ID.
        stream_type: Stream type code from ``activity_streams.constants``.
        db: Database session.

    Returns:
        List of waypoint dicts, empty when the stream does not exist.
    """
    stream = activity_streams_integration.get_stream_for_derivation(activity_id, stream_type, db)
    if stream is None or not stream.stream_waypoints:
        return []
    return stream.stream_waypoints


def _extract_valid_gps_points(map_waypoints: list[dict[str, Any]]) -> list[tuple[float, float]]:
    """Extract finite ``(lat, lon)`` coordinates from raw map waypoints.

    Args:
        map_waypoints: Map stream waypoint dicts.

    Returns:
        Ordered list of valid ``(lat, lon)`` pairs.
    """
    points: list[tuple[float, float]] = []
    for wp in map_waypoints:
        raw_lat = wp.get("lat")
        raw_lon = wp.get("lon")
        if raw_lat is None or raw_lon is None:
            continue
        lat = float(raw_lat)
        lon = float(raw_lon)
        if math.isfinite(lat) and math.isfinite(lon):
            points.append((lat, lon))
    return points


def _compute_metrics_dict(
    activity: activity_schema.ActivityRead,
    user_id: uuid.UUID,
    settings_list: list[analytics_schema.AthleteSettingsRead],
    db: Session,
) -> tuple[
    dict[str, Any],
    list[analytics_computation.BestEffortCandidate],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    """Compute all derived metrics, best efforts, and loaded streams for one activity.

    Args:
        activity: The activity DTO.
        user_id: Owning user ID.
        settings_list: Pre-fetched effective-dated athlete settings for the user.
        db: Database session.

    Returns:
        Tuple of ``(metrics_column_dict, best_effort_candidates, map_waypoints, hr_waypoints, power_waypoints)``.
    """
    act_date = _activity_date(activity)
    achieved_at = _activity_timestamp(activity)
    act_type_code = activity.activity_type.stored
    sport = analytics_computation.map_activity_type_to_sport_category(act_type_code)
    distance_m = _non_negative_float(activity.distance)
    moving_time_s = _activity_moving_time_s(activity)
    elapsed_time_s = _non_negative_float(activity.total_elapsed_time)
    elevation_gain_m = _non_negative_float(activity.elevation_gain)
    elevation_loss_m = _non_negative_float(activity.elevation_loss)
    calories = _non_negative_float(activity.calories)
    resolved = analytics_computation.resolve_athlete_settings(settings_list, act_date)

    hr_waypoints = _load_stream_waypoints(activity.id, activity_streams_constants.STREAM_TYPE_HR, db)
    power_waypoints = _load_stream_waypoints(activity.id, activity_streams_constants.STREAM_TYPE_POWER, db)
    pace_waypoints = _load_stream_waypoints(activity.id, activity_streams_constants.STREAM_TYPE_PACE, db)
    elevation_waypoints = _load_stream_waypoints(activity.id, activity_streams_constants.STREAM_TYPE_ELEVATION, db)
    speed_waypoints = _load_stream_waypoints(activity.id, activity_streams_constants.STREAM_TYPE_SPEED, db)
    map_waypoints = _load_stream_waypoints(activity.id, activity_streams_constants.STREAM_TYPE_MAP, db)

    hrss, trimp = analytics_computation.compute_hrss_and_trimp(hr_waypoints, resolved)
    pss, pss_if = analytics_computation.compute_pss(power_waypoints, resolved.ftp_watts)
    rtss: float | None = None
    rtss_if: float | None = None
    if sport == analytics_constants.SportCategory.RUN:
        rtss, rtss_if = analytics_computation.compute_rtss(
            pace_waypoints,
            elevation_waypoints,
            resolved.running_threshold_pace_sec_km,
            distance_m,
            moving_time_s,
        )

    if pss is not None:
        stress_score = pss
        stress_source = analytics_constants.StressSource.POWER
        intensity_factor = pss_if
    elif hrss is not None:
        stress_score = hrss
        stress_source = analytics_constants.StressSource.HR
        hours = moving_time_s / 3600.0 if moving_time_s > 0.0 else 0.0
        intensity_factor = round(math.sqrt(hrss / (100.0 * hours)), 4) if hours > 0.0 and hrss >= 0.0 else None
    elif rtss is not None:
        stress_score = rtss
        stress_source = analytics_constants.StressSource.PACE
        intensity_factor = rtss_if
    else:
        stress_score = round((moving_time_s / 3600.0) * analytics_constants.DURATION_FALLBACK_STRESS_PER_HOUR, 2)
        stress_source = analytics_constants.StressSource.DURATION
        intensity_factor = None

    hr_zones_seconds = (
        analytics_computation.compute_zone_seconds(hr_waypoints, "hr", resolved.hr_zones) if hr_waypoints else None
    )
    power_zones_seconds = (
        analytics_computation.compute_zone_seconds(power_waypoints, "power", resolved.power_zones)
        if power_waypoints
        else None
    )
    pace_zones_seconds = (
        analytics_computation.compute_pace_zone_seconds(pace_waypoints, resolved.pace_zones) if pace_waypoints else None
    )

    gps_points = _extract_valid_gps_points(map_waypoints)
    simplified_polyline: str | None = None
    min_lat: float | None = None
    max_lat: float | None = None
    min_lon: float | None = None
    max_lon: float | None = None
    if len(gps_points) >= 2:
        simplified = analytics_computation.simplify_gps_points(gps_points)
        simplified_polyline = analytics_computation.encode_polyline(simplified)
        lats = [p[0] for p in gps_points]
        lons = [p[1] for p in gps_points]
        min_lat = min(lats)
        max_lat = max(lats)
        min_lon = min(lons)
        max_lon = max(lons)

    best_efforts = analytics_computation.extract_best_efforts(
        sport,
        map_waypoints,
        speed_waypoints,
        power_waypoints,
        achieved_at,
    )

    metrics_dict: dict[str, Any] = {
        "activity_id": activity.id,
        "user_id": user_id,
        "activity_date": act_date,
        "activity_type": act_type_code,
        "sport_category": sport.value,
        "distance_m": distance_m,
        "moving_time_s": moving_time_s,
        "elapsed_time_s": elapsed_time_s,
        "elevation_gain_m": elevation_gain_m,
        "elevation_loss_m": elevation_loss_m,
        "calories": calories,
        "trimp": trimp,
        "hrss": hrss,
        "pss": pss,
        "rtss": rtss,
        "stress_score": stress_score,
        "stress_source": stress_source.value,
        "intensity_factor": intensity_factor,
        "hr_zones_seconds": hr_zones_seconds,
        "power_zones_seconds": power_zones_seconds,
        "pace_zones_seconds": pace_zones_seconds,
        "simplified_polyline": simplified_polyline,
        "min_lat": min_lat,
        "max_lat": max_lat,
        "min_lon": min_lon,
        "max_lon": max_lon,
        "computed_at": datetime.now(UTC),
    }
    return metrics_dict, best_efforts, map_waypoints, hr_waypoints, power_waypoints


def _bboxes_overlap(
    min_lat_a: float,
    max_lat_a: float,
    min_lon_a: float,
    max_lon_a: float,
    min_lat_b: float,
    max_lat_b: float,
    min_lon_b: float,
    max_lon_b: float,
    pad_deg: float = 0.001,
) -> bool:
    """Return whether two lat/lon bounding boxes overlap with ``pad_deg`` margin.

    Args:
        min_lat_a: Box A minimum latitude.
        max_lat_a: Box A maximum latitude.
        min_lon_a: Box A minimum longitude.
        max_lon_a: Box A maximum longitude.
        min_lat_b: Box B minimum latitude.
        max_lat_b: Box B maximum latitude.
        min_lon_b: Box B minimum longitude.
        max_lon_b: Box B maximum longitude.
        pad_deg: Margin in decimal degrees.

    Returns:
        True when the padded boxes intersect.
    """
    return (
        max_lat_a + pad_deg >= min_lat_b
        and min_lat_a - pad_deg <= max_lat_b
        and max_lon_a + pad_deg >= min_lon_b
        and min_lon_a - pad_deg <= max_lon_b
    )


def _match_segments_for_activity(
    activity: activity_schema.ActivityRead,
    metrics: analytics_schema.ActivityAnalyticsRead,
    map_waypoints: list[dict[str, Any]],
    hr_waypoints: list[dict[str, Any]],
    power_waypoints: list[dict[str, Any]],
    segments: list[analytics_schema.PrivateSegmentRead],
    user_id: uuid.UUID,
    db: Session,
) -> int:
    """Match an activity against all applicable private segments and stage its efforts.

    Args:
        activity: Activity read DTO.
        metrics: Persisted activity analytics DTO.
        map_waypoints: Activity map waypoints.
        hr_waypoints: Activity heart-rate waypoints.
        power_waypoints: Activity power waypoints.
        segments: User's private segments.
        user_id: Owning user ID.
        db: Database session.

    Returns:
        Count of matched segment efforts.
    """
    if (
        not map_waypoints
        or not segments
        or metrics.min_lat is None
        or metrics.max_lat is None
        or metrics.min_lon is None
        or metrics.max_lon is None
    ):
        analytics_crud.replace_activity_segment_efforts(activity.id, user_id, [], db)
        return 0

    achieved_at = _activity_timestamp(activity)
    matched: list[tuple[uuid.UUID, analytics_computation.SegmentMatchResult, datetime]] = []
    for seg in segments:
        if seg.sport_category != metrics.sport_category:
            continue
        if not _bboxes_overlap(
            metrics.min_lat,
            metrics.max_lat,
            metrics.min_lon,
            metrics.max_lon,
            seg.min_lat,
            seg.max_lat,
            seg.min_lon,
            seg.max_lon,
        ):
            continue
        seg_points = analytics_computation.decode_polyline(seg.polyline)
        result = analytics_computation.match_segment_on_track(
            seg_points,
            map_waypoints,
            hr_waypoints,
            power_waypoints,
        )
        if result is not None:
            matched.append((seg.id, result, achieved_at))

    analytics_crud.replace_activity_segment_efforts(activity.id, user_id, matched, db)
    return len(matched)


def _iter_user_activities(user_id: uuid.UUID, db: Session) -> list[activity_schema.ActivityRead]:
    """Fetch all of a user's activities in bounded pages via the activities integration surface.

    Args:
        user_id: Owning user ID.
        db: Database session.

    Returns:
        All activities owned by ``user_id``.
    """
    collected: list[activity_schema.ActivityRead] = []
    page_number = 1
    while True:
        batch = activity_integration.list_user_activities_page(
            user_id,
            db,
            page_number=page_number,
            num_records=analytics_constants.ACTIVITY_FETCH_BATCH_SIZE,
        )
        if not batch:
            break
        collected.extend(batch)
        if len(batch) < analytics_constants.ACTIVITY_FETCH_BATCH_SIZE:
            break
        page_number += 1
    return collected


# --- Lifecycle computation (subscribers & recompute) -----------------------------------------


def compute_and_store_activity_analytics(
    activity_id: uuid.UUID,
    user_id: uuid.UUID,
    db: Session,
) -> analytics_schema.ActivityAnalyticsRead | None:
    """Idempotently compute and persist analytics, best efforts, and segment matches for one activity.

    Used by event subscribers on ``activity.created`` and ``activity.updated``.

    Args:
        activity_id: Activity ID.
        user_id: Owning user ID.
        db: Database session.

    Returns:
        The persisted :class:`ActivityAnalyticsRead` DTO, or None if the activity no longer exists.
    """
    try:
        activity = activity_integration.get_readable_activity(activity_id, user_id, db)
    except core_exceptions.NotFoundError:
        return None

    owner_id = activity.user_id or user_id
    settings_list = analytics_crud.list_all_athlete_settings(owner_id, db)
    metrics_dict, best_efforts, map_wp, hr_wp, power_wp = _compute_metrics_dict(
        activity,
        owner_id,
        settings_list,
        db,
    )
    metrics = analytics_crud.upsert_activity_analytics(metrics_dict, db)
    analytics_crud.replace_activity_best_efforts(activity.id, owner_id, best_efforts, db)
    segments = analytics_crud.list_all_segments(owner_id, db)
    _match_segments_for_activity(activity, metrics, map_wp, hr_wp, power_wp, segments, owner_id, db)
    db.commit()
    logger.debug(
        "Computed analytics for activity",
        extra=core_logger.context(activity_id=activity.id, user_id=owner_id, stress_score=metrics.stress_score),
    )
    return metrics


def delete_activity_analytics(activity_id: uuid.UUID, db: Session) -> None:
    """Idempotently remove all stored analytics rows belonging to a deleted activity.

    Args:
        activity_id: Deleted activity ID.
        db: Database session.
    """
    analytics_crud.delete_activity_analytics_rows(activity_id, db)
    db.commit()
    logger.debug("Deleted analytics rows for activity", extra=core_logger.context(activity_id=activity_id))


def recompute_user_analytics(user_id: uuid.UUID, db: Session) -> analytics_schema.RecomputeResponse:
    """Recompute analytics metrics, best efforts, and segment matches for all of a user's activities.

    Args:
        user_id: Authenticated user ID.
        db: Database session.

    Returns:
        Summary of processed activities and matched segment efforts.
    """
    activities = _iter_user_activities(user_id, db)
    settings_list = analytics_crud.list_all_athlete_settings(user_id, db)
    segments = analytics_crud.list_all_segments(user_id, db)
    segments_matched = 0

    for activity in activities:
        metrics_dict, best_efforts, map_wp, hr_wp, power_wp = _compute_metrics_dict(
            activity,
            user_id,
            settings_list,
            db,
        )
        metrics = analytics_crud.upsert_activity_analytics(metrics_dict, db)
        analytics_crud.replace_activity_best_efforts(activity.id, user_id, best_efforts, db)
        segments_matched += _match_segments_for_activity(
            activity,
            metrics,
            map_wp,
            hr_wp,
            power_wp,
            segments,
            user_id,
            db,
        )

    db.commit()
    logger.info(
        "Recomputed analytics for user",
        extra=core_logger.context(
            user_id=user_id,
            activities_processed=len(activities),
            segments_matched=segments_matched,
        ),
    )
    return analytics_schema.RecomputeResponse(
        activities_processed=len(activities),
        segments_matched=segments_matched,
    )


# --- AthleteSettings service -----------------------------------------------------------------


def list_athlete_settings(
    user_id: uuid.UUID,
    db: Session,
    *,
    page_number: int = 1,
    num_records: int = core_pagination.DEFAULT_NUM_RECORDS,
) -> analytics_schema.AthleteSettingsPage:
    """Return one page of the authenticated user's effective-dated athlete settings.

    Args:
        user_id: Owning user ID.
        db: Database session.
        page_number: 1-based page number.
        num_records: Page size.

    Returns:
        Paginated envelope of athlete settings.
    """
    items = analytics_crud.list_athlete_settings(user_id, db, page_number=page_number, num_records=num_records)
    total = analytics_crud.count_athlete_settings(user_id, db)
    return analytics_schema.AthleteSettingsPage.build(items, total, page_number, num_records)


def get_athlete_settings(
    settings_id: uuid.UUID,
    user_id: uuid.UUID,
    db: Session,
) -> analytics_schema.AthleteSettingsRead:
    """Retrieve one athlete settings record belonging to ``user_id``.

    Args:
        settings_id: Settings ID.
        user_id: Owning user ID.
        db: Database session.

    Returns:
        The settings DTO.

    Raises:
        NotFoundError: When not found for ``user_id``.
    """
    found = analytics_crud.get_athlete_settings(settings_id, user_id, db)
    if found is None:
        raise core_exceptions.NotFoundError("Athlete settings not found")
    return found


def create_athlete_settings(
    user_id: uuid.UUID,
    payload: analytics_schema.AthleteSettingsCreate,
    db: Session,
) -> analytics_schema.AthleteSettingsRead:
    """Create a new effective-dated athlete settings record and commit.

    Args:
        user_id: Owning user ID.
        payload: Validated settings payload.
        db: Database session.

    Returns:
        The created settings DTO.
    """
    created = analytics_crud.create_athlete_settings(user_id, payload, db)
    db.commit()
    logger.info(
        "Created athlete settings",
        extra=core_logger.context(user_id=user_id, settings_id=created.id, effective_from=str(created.effective_from)),
    )
    return created


def update_athlete_settings(
    settings_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: analytics_schema.AthleteSettingsUpdate,
    db: Session,
    *,
    if_match: str,
) -> analytics_schema.AthleteSettingsRead:
    """Replace an existing athlete settings record under optimistic concurrency.

    Args:
        settings_id: Settings ID.
        user_id: Owning user ID.
        payload: Full replacement payload.
        db: Database session.
        if_match: Required ``If-Match`` ETag header value.

    Returns:
        The updated settings DTO.
    """
    with core_etag.refuse_stale_write(
        db,
        "athlete settings",
        lambda: analytics_crud.athlete_settings_exists(settings_id, user_id, db),
        "Athlete settings not found",
    ):
        updated = analytics_crud.update_athlete_settings(settings_id, user_id, payload, db, if_match=if_match)
        db.commit()
    logger.info(
        "Updated athlete settings",
        extra=core_logger.context(user_id=user_id, settings_id=settings_id, version=updated.version),
    )
    return updated


def delete_athlete_settings(settings_id: uuid.UUID, user_id: uuid.UUID, db: Session) -> None:
    """Delete an athlete settings record owned by ``user_id``.

    Args:
        settings_id: Settings ID.
        user_id: Owning user ID.
        db: Database session.
    """
    analytics_crud.delete_athlete_settings(settings_id, user_id, db)
    db.commit()
    logger.info(
        "Deleted athlete settings",
        extra=core_logger.context(user_id=user_id, settings_id=settings_id),
    )


# --- Activity analytics read -----------------------------------------------------------------


def get_activity_analytics(
    activity_id: uuid.UUID,
    requester_user_id: uuid.UUID,
    db: Session,
) -> analytics_schema.ActivityAnalyticsRead:
    """Return analytics metrics for an activity the caller is allowed to view.

    Returns cached stored metrics when available, or computes them in memory on demand
    without mutating the database during a read.

    Args:
        activity_id: Activity ID.
        requester_user_id: Authenticated caller ID.
        db: Database session.

    Returns:
        Serialized :class:`ActivityAnalyticsRead` DTO.
    """
    activity = activity_integration.get_readable_activity(activity_id, requester_user_id, db)
    cached = analytics_crud.get_activity_analytics_by_activity_id(activity_id, db)
    if cached is not None:
        return cached

    owner_id = activity.user_id or requester_user_id
    settings_list = analytics_crud.list_all_athlete_settings(owner_id, db)
    metrics_dict, _, _, _, _ = _compute_metrics_dict(activity, owner_id, settings_list, db)
    metrics_dict["id"] = uuid.uuid4()
    return analytics_schema.ActivityAnalyticsRead.model_validate(metrics_dict)


# --- Fitness trend, zones, year progressions, best efforts, heatmap --------------------------


def get_fitness_trend(
    user_id: uuid.UUID,
    db: Session,
    *,
    days: int = 180,
    sport_category: analytics_constants.SportCategoryFilter = analytics_constants.SportCategoryFilter.ALL,
    end_date: date | None = None,
) -> analytics_schema.FitnessTrendResponse:
    """Build the CTL/ATL/TSB fitness trend curve over the requested lookback window.

    Args:
        user_id: Authenticated user ID.
        db: Database session.
        days: Number of trailing calendar days to return, or ``0`` for all available history.
        sport_category: Sport filter (or ``all``).
        end_date: Optional inclusive end date (defaults to UTC today).

    Returns:
        :class:`FitnessTrendResponse` with daily points and latest status.
    """
    resolved_end = end_date or datetime.now(UTC).date()
    sport = _sport_filter_to_category(sport_category)

    rows = analytics_crud.list_activity_analytics(
        user_id,
        db,
        sport_category=sport,
        end_date=resolved_end,
    )
    if days == 0:
        start_date = min(row.activity_date for row in rows) if rows else resolved_end - timedelta(days=89)
    else:
        start_date = resolved_end - timedelta(days=days - 1)
    daily_stress: dict[date, float] = defaultdict(float)
    for row in rows:
        daily_stress[row.activity_date] += row.stress_score

    points = analytics_computation.compute_fitness_trend(daily_stress, start_date, resolved_end)
    latest = points[-1] if points else None
    return analytics_schema.FitnessTrendResponse(
        start_date=start_date,
        end_date=resolved_end,
        sport_category=sport_category,
        current_ctl=latest.ctl if latest is not None else 0.0,
        current_atl=latest.atl if latest is not None else 0.0,
        current_tsb=latest.tsb if latest is not None else 0.0,
        current_form_zone=latest.form_zone if latest is not None else analytics_constants.FormZone.NEUTRAL,
        points=points,
    )


def get_zone_distribution(
    user_id: uuid.UUID,
    db: Session,
    *,
    days: int = 90,
    metric: analytics_constants.ZoneMetric = analytics_constants.ZoneMetric.HR,
    sport_category: analytics_constants.SportCategoryFilter = analytics_constants.SportCategoryFilter.ALL,
    end_date: date | None = None,
) -> analytics_schema.ZoneDistributionResponse:
    """Aggregate time spent in physiological zones across a trailing lookback window.

    Args:
        user_id: Authenticated user ID.
        db: Database session.
        days: Lookback window in days.
        metric: Zone metric (``hr``, ``power``, or ``pace``).
        sport_category: Sport filter (or ``all``).
        end_date: Optional inclusive end date (defaults to UTC today).

    Returns:
        :class:`ZoneDistributionResponse` with per-zone totals and percentages.
    """
    resolved_end = end_date or datetime.now(UTC).date()
    start_date = resolved_end - timedelta(days=days - 1)
    sport = _sport_filter_to_category(sport_category)

    settings_list = analytics_crud.list_all_athlete_settings(user_id, db)
    resolved_settings = analytics_computation.resolve_athlete_settings(settings_list, resolved_end)

    if metric == analytics_constants.ZoneMetric.HR:
        bounds = resolved_settings.hr_zones
        labels = _HR_ZONE_LABELS
        attr = "hr_zones_seconds"
    elif metric == analytics_constants.ZoneMetric.POWER:
        bounds = resolved_settings.power_zones
        labels = _POWER_ZONE_LABELS
        attr = "power_zones_seconds"
    else:
        bounds = resolved_settings.pace_zones
        labels = _PACE_ZONE_LABELS
        attr = "pace_zones_seconds"

    rows = analytics_crud.list_activity_analytics(
        user_id,
        db,
        sport_category=sport,
        start_date=start_date,
        end_date=resolved_end,
    )

    totals = [0.0 for _ in bounds]
    weekly_totals: dict[date, list[float]] = {}
    for row in rows:
        values: list[float] | None = getattr(row, attr)
        if not values:
            continue
        week_start = row.activity_date - timedelta(days=row.activity_date.weekday())
        week_vec = weekly_totals.get(week_start)
        if week_vec is None:
            week_vec = [0.0 for _ in bounds]
            weekly_totals[week_start] = week_vec
        for idx, sec in enumerate(values):
            if idx < len(totals):
                val = float(sec)
                totals[idx] += val
                week_vec[idx] += val

    grand_total = sum(totals)
    buckets: list[analytics_schema.ZoneDistributionBucket] = []
    for idx, (low, high) in enumerate(bounds):
        sec = round(totals[idx], 2)
        pct = round((sec / grand_total) * 100.0, 2) if grand_total > 0.0 else 0.0
        label = labels[idx] if idx < len(labels) else f"Zone {idx + 1}"
        buckets.append(
            analytics_schema.ZoneDistributionBucket(
                zone=idx + 1,
                label=label,
                min_value=low,
                max_value=high,
                seconds=sec,
                percentage=pct,
            )
        )

    weekly: list[analytics_schema.WeeklyZoneBucket] = []
    for week_start in sorted(weekly_totals.keys()):
        week_vec = weekly_totals[week_start]
        week_total = sum(week_vec)
        if week_total <= 0.0:
            continue
        weekly.append(
            analytics_schema.WeeklyZoneBucket(
                week_start=week_start,
                zones={f"z{idx + 1}": round(sec, 2) for idx, sec in enumerate(week_vec)},
                total_seconds=round(week_total, 2),
            )
        )

    return analytics_schema.ZoneDistributionResponse(
        metric=metric,
        sport_category=sport_category,
        days=days,
        total_seconds=round(grand_total, 2),
        zones=buckets,
        weekly=weekly,
    )


def get_year_progressions(
    user_id: uuid.UUID,
    db: Session,
    *,
    metric: analytics_constants.YearProgressionMetric = analytics_constants.YearProgressionMetric.DISTANCE,
    sport_category: analytics_constants.SportCategoryFilter = analytics_constants.SportCategoryFilter.ALL,
) -> analytics_schema.YearProgressionsResponse:
    """Compute cumulative day-of-year progression curves across all years with data.

    Args:
        user_id: Authenticated user ID.
        db: Database session.
        metric: Cumulative metric to plot.
        sport_category: Sport filter (or ``all``).

    Returns:
        :class:`YearProgressionsResponse` with one series per calendar year.
    """
    sport = _sport_filter_to_category(sport_category)
    rows = analytics_crud.list_activity_analytics(user_id, db, sport_category=sport)

    by_year_day: dict[int, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    for row in rows:
        year = row.activity_date.year
        day_of_year = row.activity_date.timetuple().tm_yday
        if metric == analytics_constants.YearProgressionMetric.DISTANCE:
            inc = row.distance_m
        elif metric == analytics_constants.YearProgressionMetric.TIME:
            inc = row.moving_time_s
        elif metric == analytics_constants.YearProgressionMetric.ELAPSED_TIME:
            inc = row.elapsed_time_s
        elif metric == analytics_constants.YearProgressionMetric.ELEVATION:
            inc = row.elevation_gain_m
        elif metric == analytics_constants.YearProgressionMetric.ELEVATION_LOSS:
            inc = row.elevation_loss_m
        elif metric == analytics_constants.YearProgressionMetric.STRESS:
            inc = row.stress_score
        elif metric == analytics_constants.YearProgressionMetric.CALORIES:
            inc = row.calories
        else:
            inc = 1.0
        by_year_day[year][day_of_year] += inc

    series_list: list[analytics_schema.YearProgressionSeries] = []
    for year in sorted(by_year_day.keys()):
        day_map = by_year_day[year]
        cumulative = 0.0
        points: list[analytics_schema.YearProgressionPoint] = []
        for doy in sorted(day_map.keys()):
            cumulative += day_map[doy]
            points.append(
                analytics_schema.YearProgressionPoint(
                    day_of_year=doy,
                    cumulative_value=round(cumulative, 2),
                )
            )
        series_list.append(
            analytics_schema.YearProgressionSeries(
                year=year,
                total_value=round(cumulative, 2),
                points=points,
            )
        )

    return analytics_schema.YearProgressionsResponse(
        metric=metric,
        sport_category=sport_category,
        years=series_list,
    )


def _is_power_effort_key(effort_key: str) -> bool:
    """Return whether an effort key represents peak rolling power (higher is better).

    Args:
        effort_key: Effort identifier string.

    Returns:
        True for ``power_*`` efforts.
    """
    return effort_key.startswith("power_")


def get_best_efforts(
    user_id: uuid.UUID,
    db: Session,
    *,
    sport_category: analytics_constants.SportCategoryFilter = analytics_constants.SportCategoryFilter.ALL,
) -> analytics_schema.BestEffortsResponse:
    """Group all stored best efforts by ``(sport_category, effort_key)`` and rank personal records.

    Args:
        user_id: Authenticated user ID.
        db: Database session.
        sport_category: Sport filter (or ``all``).

    Returns:
        :class:`BestEffortsResponse` with the personal record and top-10 history per effort key.
    """
    sport = _sport_filter_to_category(sport_category)
    efforts = analytics_crud.list_best_efforts(user_id, db, sport_category=sport)

    grouped: dict[tuple[analytics_constants.SportCategory, str], list[analytics_schema.BestEffortRead]] = defaultdict(
        list
    )
    for effort in efforts:
        grouped[(effort.sport_category, effort.effort_key)].append(effort)

    records: list[analytics_schema.BestEffortRecord] = []
    for (group_sport, effort_key), items in sorted(grouped.items(), key=lambda kv: (kv[0][0].value, kv[0][1])):
        if _is_power_effort_key(effort_key):
            ranked = sorted(items, key=lambda e: (-(e.average_power or 0.0), e.achieved_at))
        else:
            ranked = sorted(items, key=lambda e: (e.elapsed_seconds, e.achieved_at))
        records.append(
            analytics_schema.BestEffortRecord(
                sport_category=group_sport,
                effort_key=effort_key,
                best=ranked[0],
                history=ranked[:10],
            )
        )

    return analytics_schema.BestEffortsResponse(sport_category=sport_category, records=records)


def get_heatmap(
    user_id: uuid.UUID,
    db: Session,
    *,
    sport_category: analytics_constants.SportCategoryFilter = analytics_constants.SportCategoryFilter.ALL,
    start_date: date | None = None,
    end_date: date | None = None,
    min_lat: float | None = None,
    max_lat: float | None = None,
    min_lon: float | None = None,
    max_lon: float | None = None,
) -> analytics_schema.HeatmapResponse:
    """Return simplified encoded GPS tracks matching sport, date, and geographic filters.

    Args:
        user_id: Authenticated user ID.
        db: Database session.
        sport_category: Sport filter (or ``all``).
        start_date: Optional inclusive start date.
        end_date: Optional inclusive end date.
        min_lat: Optional viewport minimum latitude.
        max_lat: Optional viewport maximum latitude.
        min_lon: Optional viewport minimum longitude.
        max_lon: Optional viewport maximum longitude.

    Returns:
        :class:`HeatmapResponse` with matching encoded tracks.
    """
    sport = _sport_filter_to_category(sport_category)
    rows = analytics_crud.list_activity_analytics(
        user_id,
        db,
        sport_category=sport,
        start_date=start_date,
        end_date=end_date,
        require_polyline=True,
        min_lat=min_lat,
        max_lat=max_lat,
        min_lon=min_lon,
        max_lon=max_lon,
    )
    tracks = [
        analytics_schema.HeatmapTrack(
            activity_id=row.activity_id,
            activity_date=row.activity_date,
            sport_category=row.sport_category,
            polyline=row.simplified_polyline,
            min_lat=row.min_lat,
            max_lat=row.max_lat,
            min_lon=row.min_lon,
            max_lon=row.max_lon,
        )
        for row in rows
        if row.simplified_polyline
        and row.min_lat is not None
        and row.max_lat is not None
        and row.min_lon is not None
        and row.max_lon is not None
    ]
    return analytics_schema.HeatmapResponse(
        sport_category=sport_category,
        track_count=len(tracks),
        tracks=tracks,
    )


# --- Private segments ------------------------------------------------------------------------


def list_segments(
    user_id: uuid.UUID,
    db: Session,
    *,
    page_number: int = 1,
    num_records: int = core_pagination.DEFAULT_NUM_RECORDS,
) -> analytics_schema.PrivateSegmentPage:
    """List one page of the authenticated user's private segments.

    Args:
        user_id: Owning user ID.
        db: Database session.
        page_number: 1-based page number.
        num_records: Page size.

    Returns:
        Paginated private segment list.
    """
    items = analytics_crud.list_segments(user_id, db, page_number=page_number, num_records=num_records)
    total = analytics_crud.count_segments(user_id, db)
    return analytics_schema.PrivateSegmentPage.build(items, total, page_number, num_records)


def get_segment(
    segment_id: uuid.UUID,
    user_id: uuid.UUID,
    db: Session,
) -> analytics_schema.PrivateSegmentRead:
    """Retrieve one private segment owned by ``user_id``.

    Args:
        segment_id: Segment ID.
        user_id: Owning user ID.
        db: Database session.

    Returns:
        The private segment DTO.

    Raises:
        NotFoundError: When the segment does not exist for ``user_id``.
    """
    segment = analytics_crud.get_segment(segment_id, user_id, db)
    if segment is None:
        raise core_exceptions.NotFoundError("Segment not found")
    return segment


def _match_single_segment_across_history(
    segment: analytics_schema.PrivateSegmentRead,
    user_id: uuid.UUID,
    db: Session,
) -> int:
    """Scan candidate activities overlapping ``segment`` and replace its matched efforts.

    Args:
        segment: Private segment DTO.
        user_id: Owning user ID.
        db: Database session.

    Returns:
        Count of matched efforts.
    """
    seg_points = analytics_computation.decode_polyline(segment.polyline)
    if len(seg_points) < 2:
        analytics_crud.replace_segment_efforts_for_segment(segment.id, user_id, [], db)
        return 0

    pad = 0.001
    candidates = analytics_crud.list_activity_analytics(
        user_id,
        db,
        sport_category=segment.sport_category,
        require_polyline=True,
        min_lat=segment.min_lat - pad,
        max_lat=segment.max_lat + pad,
        min_lon=segment.min_lon - pad,
        max_lon=segment.max_lon + pad,
    )

    matched: list[tuple[uuid.UUID, analytics_computation.SegmentMatchResult, datetime]] = []
    seen_activity_ids: set[uuid.UUID] = set()

    # Include the source activity even if analytics have not been recomputed for it yet.
    candidate_ids: list[tuple[uuid.UUID, datetime]] = [
        (
            row.activity_id,
            datetime(row.activity_date.year, row.activity_date.month, row.activity_date.day, tzinfo=UTC),
        )
        for row in candidates
    ]
    if segment.source_activity_id is not None and not any(
        act_id == segment.source_activity_id for act_id, _ in candidate_ids
    ):
        candidate_ids.append((segment.source_activity_id, segment.created_at))

    for act_id, fallback_dt in candidate_ids:
        if act_id in seen_activity_ids:
            continue
        seen_activity_ids.add(act_id)
        map_wp = _load_stream_waypoints(act_id, activity_streams_constants.STREAM_TYPE_MAP, db)
        if len(map_wp) < 2:
            continue
        hr_wp = _load_stream_waypoints(act_id, activity_streams_constants.STREAM_TYPE_HR, db)
        power_wp = _load_stream_waypoints(act_id, activity_streams_constants.STREAM_TYPE_POWER, db)
        match = analytics_computation.match_segment_on_track(seg_points, map_wp, hr_wp, power_wp)
        if match is None:
            continue
        achieved_at = fallback_dt
        try:
            activity = activity_integration.get_readable_activity(act_id, user_id, db)
            achieved_at = _activity_timestamp(activity)
        except core_exceptions.NotFoundError:
            pass
        matched.append((act_id, match, achieved_at))

    analytics_crud.replace_segment_efforts_for_segment(segment.id, user_id, matched, db)
    return len(matched)


def create_segment(
    user_id: uuid.UUID,
    payload: analytics_schema.PrivateSegmentCreate,
    db: Session,
) -> analytics_schema.PrivateSegmentRead:
    """Carve a private segment from an activity's GPS stream and match historical efforts.

    Args:
        user_id: Authenticated user ID.
        payload: Segment creation parameters.
        db: Database session.

    Returns:
        The newly created :class:`PrivateSegmentRead` DTO.

    Raises:
        AccessConcealedError: When the source activity belongs to another user.
        InvalidInputError: When the activity has no GPS stream or indices are out of bounds.
    """
    activity = activity_integration.get_readable_activity(payload.activity_id, user_id, db)
    if activity.user_id != user_id:
        logger.warning(
            "Denied segment creation from another user's activity",
            extra=core_logger.context(user_id=user_id, activity_id=payload.activity_id),
        )
        raise core_exceptions.AccessConcealedError("Activity not found")

    map_waypoints = _load_stream_waypoints(activity.id, activity_streams_constants.STREAM_TYPE_MAP, db)
    if len(map_waypoints) < 2:
        raise core_exceptions.InvalidInputError("Source activity has no GPS map stream")

    if payload.end_index >= len(map_waypoints):
        raise core_exceptions.InvalidInputError(
            f"end_index ({payload.end_index}) exceeds activity map stream length ({len(map_waypoints)})"
        )

    sliced_map = map_waypoints[payload.start_index : payload.end_index + 1]
    coords = _extract_valid_gps_points(sliced_map)
    if len(coords) < 2:
        raise core_exceptions.InvalidInputError("Selected waypoint range contains fewer than 2 valid GPS points")

    distance_m = sum(
        analytics_computation.haversine_m(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
        for i in range(len(coords) - 1)
    )

    elevation_gain_m = 0.0
    ele_waypoints = _load_stream_waypoints(activity.id, activity_streams_constants.STREAM_TYPE_ELEVATION, db)
    if len(ele_waypoints) == len(map_waypoints):
        sliced_ele = ele_waypoints[payload.start_index : payload.end_index + 1]
        prev_e: float | None = None
        for wp in sliced_ele:
            raw_e = wp.get("ele")
            if raw_e is None or isinstance(raw_e, bool):
                continue
            cur_e = float(raw_e)
            if not math.isfinite(cur_e):
                continue
            if prev_e is not None and cur_e > prev_e:
                elevation_gain_m += cur_e - prev_e
            prev_e = cur_e

    lats = [c[0] for c in coords]
    lons = [c[1] for c in coords]
    sport = analytics_computation.map_activity_type_to_sport_category(activity.activity_type.stored)

    segment = analytics_crud.create_segment(
        {
            "user_id": user_id,
            "name": payload.name.strip(),
            "description": payload.description,
            "sport_category": sport.value,
            "source_activity_id": activity.id,
            "distance_m": round(distance_m, 2),
            "elevation_gain_m": round(elevation_gain_m, 2),
            "polyline": analytics_computation.encode_polyline(coords),
            "start_lat": coords[0][0],
            "start_lon": coords[0][1],
            "end_lat": coords[-1][0],
            "end_lon": coords[-1][1],
            "min_lat": min(lats),
            "max_lat": max(lats),
            "min_lon": min(lons),
            "max_lon": max(lons),
            "created_at": datetime.now(UTC),
        },
        db,
    )
    _match_single_segment_across_history(segment, user_id, db)
    db.commit()
    logger.info(
        "Created private segment",
        extra=core_logger.context(user_id=user_id, segment_id=segment.id, activity_id=activity.id),
    )
    return segment


def delete_segment(segment_id: uuid.UUID, user_id: uuid.UUID, db: Session) -> None:
    """Delete a private segment owned by ``user_id``.

    Args:
        segment_id: Segment ID.
        user_id: Owning user ID.
        db: Database session.
    """
    analytics_crud.delete_segment(segment_id, user_id, db)
    db.commit()
    logger.info("Deleted private segment", extra=core_logger.context(user_id=user_id, segment_id=segment_id))


def list_segment_efforts(
    segment_id: uuid.UUID,
    user_id: uuid.UUID,
    db: Session,
    *,
    page_number: int = 1,
    num_records: int = core_pagination.DEFAULT_NUM_RECORDS,
) -> analytics_schema.SegmentEffortPage:
    """List one page of efforts for a private segment owned by ``user_id``.

    Args:
        segment_id: Segment ID.
        user_id: Owning user ID.
        db: Database session.
        page_number: 1-based page number.
        num_records: Page size.

    Returns:
        Paginated efforts ordered fastest first.
    """
    get_segment(segment_id, user_id, db)
    items = analytics_crud.list_segment_efforts(
        segment_id,
        user_id,
        db,
        page_number=page_number,
        num_records=num_records,
    )
    total = analytics_crud.count_segment_efforts(segment_id, user_id, db)
    return analytics_schema.SegmentEffortPage.build(items, total, page_number, num_records)


def rematch_segment(
    segment_id: uuid.UUID,
    user_id: uuid.UUID,
    db: Session,
) -> analytics_schema.SegmentRematchResponse:
    """Rematch a private segment against all candidate historical activities.

    Args:
        segment_id: Segment ID.
        user_id: Owning user ID.
        db: Database session.

    Returns:
        :class:`SegmentRematchResponse` reporting matched effort count.
    """
    segment = get_segment(segment_id, user_id, db)
    matched_count = _match_single_segment_across_history(segment, user_id, db)
    db.commit()
    logger.info(
        "Rematched private segment",
        extra=core_logger.context(user_id=user_id, segment_id=segment_id, efforts_matched=matched_count),
    )
    return analytics_schema.SegmentRematchResponse(segment_id=segment_id, efforts_matched=matched_count)


# --- Eddington, Calendar, Rewind -------------------------------------------------------------


def get_eddington(
    user_id: uuid.UUID,
    db: Session,
    *,
    sport_category: analytics_constants.SportCategoryFilter = analytics_constants.SportCategoryFilter.RIDE,
) -> analytics_schema.EddingtonResponse:
    """Compute the athlete's Eddington number and histogram for the requested sport.

    Args:
        user_id: Authenticated user ID.
        db: Database session.
        sport_category: Sport category filter (defaults to ``ride``).

    Returns:
        :class:`EddingtonResponse` with Eddington number, days needed, and histogram.
    """
    sport = _sport_filter_to_category(sport_category)
    rows = analytics_crud.list_activity_analytics(user_id, db, sport_category=sport)
    daily_km: dict[date, float] = defaultdict(float)
    for row in rows:
        daily_km[row.activity_date] += row.distance_m / 1000.0

    daily_values = [km for km in daily_km.values() if km > 0.0]
    eddington, days_needed, histogram = analytics_computation.compute_eddington(daily_values)
    return analytics_schema.EddingtonResponse(
        sport_category=sport_category,
        eddington_number=eddington,
        days_needed_for_next=days_needed,
        total_active_days=len(daily_values),
        histogram=histogram,
    )


def _compute_streaks(active_dates: list[date]) -> tuple[int, int]:
    """Compute ``(longest_streak_days, current_streak_days)`` from sorted unique dates.

    Args:
        active_dates: Strictly increasing list of active calendar dates.

    Returns:
        Tuple of longest streak and trailing streak ending at the final date.
    """
    if not active_dates:
        return 0, 0
    longest = 1
    current = 1
    for i in range(1, len(active_dates)):
        if (active_dates[i] - active_dates[i - 1]).days == 1:
            current += 1
            if current > longest:
                longest = current
        else:
            current = 1
    return longest, current


def get_calendar(
    user_id: uuid.UUID,
    db: Session,
    *,
    year: int,
    sport_category: analytics_constants.SportCategoryFilter = analytics_constants.SportCategoryFilter.ALL,
) -> analytics_schema.CalendarResponse:
    """Build a yearly daily activity summary calendar and streak counts.

    Args:
        user_id: Authenticated user ID.
        db: Database session.
        year: Calendar year to summarize.
        sport_category: Sport filter (or ``all``).

    Returns:
        :class:`CalendarResponse` with daily summaries and streaks.
    """
    start_date = date(year, 1, 1)
    end_date = date(year, 12, 31)
    sport = _sport_filter_to_category(sport_category)
    rows = analytics_crud.list_activity_analytics(
        user_id,
        db,
        sport_category=sport,
        start_date=start_date,
        end_date=end_date,
    )

    grouped: dict[date, list[analytics_schema.ActivityAnalyticsRead]] = defaultdict(list)
    for row in rows:
        grouped[row.activity_date].append(row)

    sorted_dates = sorted(grouped.keys())
    longest_streak, current_streak = _compute_streaks(sorted_dates)

    days: list[analytics_schema.CalendarDaySummary] = []
    for day in sorted_dates:
        day_rows = grouped[day]
        distinct_sports = sorted({r.sport_category for r in day_rows}, key=lambda s: s.value)
        days.append(
            analytics_schema.CalendarDaySummary(
                date=day,
                activity_count=len(day_rows),
                distance_m=round(sum(r.distance_m for r in day_rows), 2),
                moving_time_s=round(sum(r.moving_time_s for r in day_rows), 2),
                elevation_gain_m=round(sum(r.elevation_gain_m for r in day_rows), 2),
                stress_score=round(sum(r.stress_score for r in day_rows), 2),
                sports=distinct_sports,
            )
        )

    return analytics_schema.CalendarResponse(
        year=year,
        sport_category=sport_category,
        active_days=len(sorted_dates),
        longest_streak_days=longest_streak,
        current_streak_days=current_streak,
        days=days,
    )


def get_rewind(user_id: uuid.UUID, db: Session, *, year: int) -> analytics_schema.RewindResponse:
    """Assemble a Year-in-Review summary across all of a user's activities for ``year``.

    Args:
        user_id: Authenticated user ID.
        db: Database session.
        year: Calendar year to review.

    Returns:
        :class:`RewindResponse` summarizing totals, highlights, peak CTL, Eddington numbers, and PRs.
    """
    start_date = date(year, 1, 1)
    end_date = date(year, 12, 31)
    all_up_to_year = analytics_crud.list_activity_analytics(user_id, db, end_date=end_date)
    year_rows = [r for r in all_up_to_year if r.activity_date >= start_date]

    active_dates = sorted({r.activity_date for r in year_rows})
    longest_streak, _ = _compute_streaks(active_dates)

    month_counts: dict[int, int] = defaultdict(int)
    by_month_rows: dict[int, list[analytics_schema.ActivityAnalyticsRead]] = defaultdict(list)
    by_sport_rows: dict[analytics_constants.SportCategory, list[analytics_schema.ActivityAnalyticsRead]] = defaultdict(
        list
    )
    run_daily_km: dict[date, float] = defaultdict(float)
    ride_daily_km: dict[date, float] = defaultdict(float)

    for row in year_rows:
        month_num = row.activity_date.month
        month_counts[month_num] += 1
        by_month_rows[month_num].append(row)
        by_sport_rows[row.sport_category].append(row)
        if row.sport_category == analytics_constants.SportCategory.RUN:
            run_daily_km[row.activity_date] += row.distance_m / 1000.0
        elif row.sport_category == analytics_constants.SportCategory.RIDE:
            ride_daily_km[row.activity_date] += row.distance_m / 1000.0

    most_active_month = max(month_counts.items(), key=lambda kv: (kv[1], -kv[0]))[0] if month_counts else None

    monthly = [
        analytics_schema.RewindMonthlySummary(
            month=month_num,
            activity_count=len(by_month_rows[month_num]),
            distance_m=round(sum(r.distance_m for r in by_month_rows[month_num]), 2),
            moving_time_s=round(sum(r.moving_time_s for r in by_month_rows[month_num]), 2),
            elevation_gain_m=round(sum(r.elevation_gain_m for r in by_month_rows[month_num]), 2),
            stress_score=round(sum(r.stress_score for r in by_month_rows[month_num]), 2),
        )
        for month_num in range(1, 13)
    ]

    by_sport = sorted(
        (
            analytics_schema.RewindSportBreakdown(
                sport_category=sport,
                activity_count=len(items),
                distance_m=round(sum(r.distance_m for r in items), 2),
                moving_time_s=round(sum(r.moving_time_s for r in items), 2),
                elevation_gain_m=round(sum(r.elevation_gain_m for r in items), 2),
                stress_score=round(sum(r.stress_score for r in items), 2),
            )
            for sport, items in by_sport_rows.items()
        ),
        key=lambda b: b.moving_time_s,
        reverse=True,
    )

    longest_dist = max(year_rows, key=lambda r: r.distance_m) if year_rows else None
    biggest_climb = max(year_rows, key=lambda r: r.elevation_gain_m) if year_rows else None
    hardest_effort = max(year_rows, key=lambda r: r.stress_score) if year_rows else None

    daily_stress: dict[date, float] = defaultdict(float)
    for row in all_up_to_year:
        daily_stress[row.activity_date] += row.stress_score
    trend = analytics_computation.compute_fitness_trend(daily_stress, start_date, end_date)
    peak_ctl = round(max((pt.ctl for pt in trend), default=0.0), 2)

    edd_run, _, _ = analytics_computation.compute_eddington(list(run_daily_km.values()))
    edd_ride, _, _ = analytics_computation.compute_eddington(list(ride_daily_km.values()))

    best_efforts_resp = get_best_efforts(user_id, db)
    prs_in_year = sum(1 for rec in best_efforts_resp.records if rec.best.achieved_at.year == year)

    return analytics_schema.RewindResponse(
        year=year,
        total_activities=len(year_rows),
        total_distance_m=round(sum(r.distance_m for r in year_rows), 2),
        total_moving_time_s=round(sum(r.moving_time_s for r in year_rows), 2),
        total_elevation_gain_m=round(sum(r.elevation_gain_m for r in year_rows), 2),
        total_stress_score=round(sum(r.stress_score for r in year_rows), 2),
        active_days=len(active_dates),
        longest_streak_days=longest_streak,
        most_active_month=most_active_month,
        by_sport=by_sport,
        monthly=monthly,
        longest_distance_activity=(
            analytics_schema.RewindHighlight(
                activity_id=longest_dist.activity_id,
                activity_date=longest_dist.activity_date,
                sport_category=longest_dist.sport_category,
                value=round(longest_dist.distance_m, 2),
            )
            if longest_dist is not None and longest_dist.distance_m > 0
            else None
        ),
        biggest_climb_activity=(
            analytics_schema.RewindHighlight(
                activity_id=biggest_climb.activity_id,
                activity_date=biggest_climb.activity_date,
                sport_category=biggest_climb.sport_category,
                value=round(biggest_climb.elevation_gain_m, 2),
            )
            if biggest_climb is not None and biggest_climb.elevation_gain_m > 0
            else None
        ),
        hardest_effort_activity=(
            analytics_schema.RewindHighlight(
                activity_id=hardest_effort.activity_id,
                activity_date=hardest_effort.activity_date,
                sport_category=hardest_effort.sport_category,
                value=round(hardest_effort.stress_score, 2),
            )
            if hardest_effort is not None and hardest_effort.stress_score > 0
            else None
        ),
        peak_ctl=peak_ctl,
        eddington_run_km=edd_run,
        eddington_ride_km=edd_ride,
        personal_records_count=prs_in_year,
    )
