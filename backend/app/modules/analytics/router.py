"""HTTP routes for the analytics module, mounted under ``/api/v1/analytics``."""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, Security, status

import core.dependencies as core_dependencies
import core.etag as core_etag
import core.location as core_location
import core.pagination as core_pagination
import core.rate_limit as core_rate_limit
import modules.analytics.constants as analytics_constants
import modules.analytics.schema as analytics_schema
import modules.analytics.service as analytics_service
import modules.auth.dependencies as auth_dependencies

router = APIRouter()


# --- Athlete settings ------------------------------------------------------------------------


@router.get(
    "/athlete-settings",
    response_model=analytics_schema.AthleteSettingsPage,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def list_athlete_settings(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    page: core_pagination.ListPage,
) -> analytics_schema.AthleteSettingsPage:
    """List effective-dated physiological threshold profiles for the authenticated athlete."""
    return analytics_service.list_athlete_settings(
        token_user_id,
        db,
        page_number=page.page_number,
        num_records=page.num_records,
    )


@router.get(
    "/athlete-settings/{settings_id}",
    response_model=analytics_schema.AthleteSettingsRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_athlete_settings(
    settings_id: core_dependencies.UuidId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    response: Response,
) -> analytics_schema.AthleteSettingsRead:
    """Retrieve one effective-dated athlete threshold profile; ``ETag`` carries its version."""
    settings = analytics_service.get_athlete_settings(settings_id, token_user_id, db)
    core_etag.set_etag(response, settings.version)
    return settings


@router.post(
    "/athlete-settings",
    response_model=analytics_schema.AthleteSettingsRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def create_athlete_settings(
    request: Request,
    payload: analytics_schema.AthleteSettingsCreate,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    response: Response,
) -> analytics_schema.AthleteSettingsRead:
    """Create a new effective-dated physiological threshold profile for the authenticated athlete."""
    created = analytics_service.create_athlete_settings(token_user_id, payload, db)
    core_location.set_location(response, request, "get_athlete_settings", settings_id=created.id)
    core_etag.set_etag(response, created.version)
    return created


@router.put(
    "/athlete-settings/{settings_id}",
    response_model=analytics_schema.AthleteSettingsRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def update_athlete_settings(
    request: Request,
    settings_id: core_dependencies.UuidId,
    payload: analytics_schema.AthleteSettingsUpdate,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    response: Response,
    if_match: core_dependencies.IfMatch,
) -> analytics_schema.AthleteSettingsRead:
    """Replace an athlete threshold profile; send the current ``ETag`` in ``If-Match``."""
    updated = analytics_service.update_athlete_settings(
        settings_id,
        token_user_id,
        payload,
        db,
        if_match=if_match,
    )
    core_etag.set_etag(response, updated.version)
    return updated


@router.delete(
    "/athlete-settings/{settings_id}",
    response_model=None,
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def delete_athlete_settings(
    request: Request,
    settings_id: core_dependencies.UuidId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> None:
    """Delete an effective-dated athlete threshold profile owned by the authenticated user."""
    analytics_service.delete_athlete_settings(settings_id, token_user_id, db)


# --- Fitness trend, zones, activity detail, progressions, best efforts, heatmap --------------


@router.get(
    "/fitness-trend",
    response_model=analytics_schema.FitnessTrendResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_analytics_fitness_trend(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    days: Annotated[
        int,
        Query(ge=0, le=3650, description="Trailing lookback window in days (0 for all available history)"),
    ] = 180,
    sport_category: Annotated[
        analytics_constants.SportCategoryFilter,
        Query(description="Sport category filter"),
    ] = analytics_constants.SportCategoryFilter.ALL,
) -> analytics_schema.FitnessTrendResponse:
    """Compute daily CTL (fitness), ATL (fatigue), TSB (form), and Elevate form zone."""
    return analytics_service.get_fitness_trend(
        token_user_id,
        db,
        days=days,
        sport_category=sport_category,
    )


@router.get(
    "/zones",
    response_model=analytics_schema.ZoneDistributionResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_analytics_zones(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    days: Annotated[int, Query(ge=1, le=1825, description="Trailing lookback window in days")] = 90,
    metric: Annotated[
        analytics_constants.ZoneMetric,
        Query(description="Physiological metric whose zones to aggregate"),
    ] = analytics_constants.ZoneMetric.HR,
    sport_category: Annotated[
        analytics_constants.SportCategoryFilter,
        Query(description="Sport category filter"),
    ] = analytics_constants.SportCategoryFilter.ALL,
) -> analytics_schema.ZoneDistributionResponse:
    """Aggregate time spent in heart-rate, power, or pace zones across the lookback window."""
    return analytics_service.get_zone_distribution(
        token_user_id,
        db,
        days=days,
        metric=metric,
        sport_category=sport_category,
    )


@router.get(
    "/activities/{activity_id}",
    response_model=analytics_schema.ActivityAnalyticsRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_activity_analytics(
    activity_id: core_dependencies.UuidId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> analytics_schema.ActivityAnalyticsRead:
    """Return computed physiological metrics, zone breakdowns, and simplified route for one activity."""
    return analytics_service.get_activity_analytics(activity_id, token_user_id, db)


@router.get(
    "/year-progressions",
    response_model=analytics_schema.YearProgressionsResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_analytics_year_progressions(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    metric: Annotated[
        analytics_constants.YearProgressionMetric,
        Query(description="Cumulative metric to compare across years"),
    ] = analytics_constants.YearProgressionMetric.DISTANCE,
    sport_category: Annotated[
        analytics_constants.SportCategoryFilter,
        Query(description="Sport category filter"),
    ] = analytics_constants.SportCategoryFilter.ALL,
) -> analytics_schema.YearProgressionsResponse:
    """Compare year-over-year cumulative day-of-year training progressions."""
    return analytics_service.get_year_progressions(
        token_user_id,
        db,
        metric=metric,
        sport_category=sport_category,
    )


@router.get(
    "/best-efforts",
    response_model=analytics_schema.BestEffortsResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_analytics_best_efforts(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    sport_category: Annotated[
        analytics_constants.SportCategoryFilter,
        Query(description="Sport category filter"),
    ] = analytics_constants.SportCategoryFilter.ALL,
) -> analytics_schema.BestEffortsResponse:
    """Return all-time personal records and top effort history across standard distances and peak power durations."""
    return analytics_service.get_best_efforts(token_user_id, db, sport_category=sport_category)


@router.get(
    "/heatmap",
    response_model=analytics_schema.HeatmapResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_analytics_heatmap(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    sport_category: Annotated[
        analytics_constants.SportCategoryFilter,
        Query(description="Sport category filter"),
    ] = analytics_constants.SportCategoryFilter.ALL,
    start_date: Annotated[date | None, Query(description="Inclusive start date filter")] = None,
    end_date: Annotated[date | None, Query(description="Inclusive end date filter")] = None,
    min_lat: Annotated[float | None, Query(ge=-90.0, le=90.0, description="Viewport minimum latitude")] = None,
    max_lat: Annotated[float | None, Query(ge=-90.0, le=90.0, description="Viewport maximum latitude")] = None,
    min_lon: Annotated[float | None, Query(ge=-180.0, le=180.0, description="Viewport minimum longitude")] = None,
    max_lon: Annotated[float | None, Query(ge=-180.0, le=180.0, description="Viewport maximum longitude")] = None,
) -> analytics_schema.HeatmapResponse:
    """Return simplified encoded GPS tracks matching sport, date, and bounding-box filters."""
    return analytics_service.get_heatmap(
        token_user_id,
        db,
        sport_category=sport_category,
        start_date=start_date,
        end_date=end_date,
        min_lat=min_lat,
        max_lat=max_lat,
        min_lon=min_lon,
        max_lon=max_lon,
    )


# --- Private segments ------------------------------------------------------------------------


@router.get(
    "/segments",
    response_model=analytics_schema.PrivateSegmentPage,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def list_analytics_segments(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    page: core_pagination.ListPage,
) -> analytics_schema.PrivateSegmentPage:
    """List private GPS segments owned by the authenticated user."""
    return analytics_service.list_segments(
        token_user_id,
        db,
        page_number=page.page_number,
        num_records=page.num_records,
    )


@router.get(
    "/segments/{segment_id}",
    response_model=analytics_schema.PrivateSegmentRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_analytics_segment(
    segment_id: core_dependencies.UuidId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    response: Response,
) -> analytics_schema.PrivateSegmentRead:
    """Retrieve one private GPS segment owned by the authenticated user; ``ETag`` carries its version."""
    segment = analytics_service.get_segment(segment_id, token_user_id, db)
    core_etag.set_etag(response, segment.version)
    return segment


@router.post(
    "/segments",
    response_model=analytics_schema.PrivateSegmentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def create_analytics_segment(
    request: Request,
    payload: analytics_schema.PrivateSegmentCreate,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    response: Response,
) -> analytics_schema.PrivateSegmentRead:
    """Carve a private GPS segment from one of the user's activity tracks and match historical efforts."""
    created = analytics_service.create_segment(token_user_id, payload, db)
    core_location.set_location(response, request, "get_analytics_segment", segment_id=created.id)
    core_etag.set_etag(response, created.version)
    return created


@router.delete(
    "/segments/{segment_id}",
    response_model=None,
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def delete_analytics_segment(
    request: Request,
    segment_id: core_dependencies.UuidId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> None:
    """Delete a private GPS segment and all of its matched efforts."""
    analytics_service.delete_segment(segment_id, token_user_id, db)


@router.get(
    "/segments/{segment_id}/efforts",
    response_model=analytics_schema.SegmentEffortPage,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def list_analytics_segment_efforts(
    segment_id: core_dependencies.UuidId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    page: core_pagination.ListPage,
) -> analytics_schema.SegmentEffortPage:
    """List matched efforts for a private segment, ordered fastest elapsed time first."""
    return analytics_service.list_segment_efforts(
        segment_id,
        token_user_id,
        db,
        page_number=page.page_number,
        num_records=page.num_records,
    )


@router.post(
    "/segments/{segment_id}/rematch",
    response_model=analytics_schema.SegmentRematchResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def rematch_analytics_segment(
    request: Request,
    segment_id: core_dependencies.UuidId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> analytics_schema.SegmentRematchResponse:
    """Rematch a private GPS segment against all candidate historical activities."""
    return analytics_service.rematch_segment(segment_id, token_user_id, db)


# --- Eddington, calendar, rewind, recompute --------------------------------------------------


@router.get(
    "/eddington",
    response_model=analytics_schema.EddingtonResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_analytics_eddington(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    sport_category: Annotated[
        analytics_constants.SportCategoryFilter,
        Query(description="Sport category filter"),
    ] = analytics_constants.SportCategoryFilter.RIDE,
) -> analytics_schema.EddingtonResponse:
    """Compute the Eddington number, days needed for the next milestone, and histogram."""
    return analytics_service.get_eddington(token_user_id, db, sport_category=sport_category)


@router.get(
    "/calendar",
    response_model=analytics_schema.CalendarResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_analytics_calendar(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    year: Annotated[
        int | None,
        Query(
            ge=analytics_constants.MIN_ANALYTICS_YEAR,
            le=analytics_constants.MAX_ANALYTICS_YEAR,
            description="Calendar year to summarize (defaults to current UTC year)",
        ),
    ] = None,
    sport_category: Annotated[
        analytics_constants.SportCategoryFilter,
        Query(description="Sport category filter"),
    ] = analytics_constants.SportCategoryFilter.ALL,
) -> analytics_schema.CalendarResponse:
    """Return daily activity totals and training streaks for a calendar year."""
    resolved_year = year if year is not None else datetime.now(UTC).year
    return analytics_service.get_calendar(
        token_user_id,
        db,
        year=resolved_year,
        sport_category=sport_category,
    )


@router.get(
    "/rewind",
    response_model=analytics_schema.RewindResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_analytics_rewind(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    year: Annotated[
        int | None,
        Query(
            ge=analytics_constants.MIN_ANALYTICS_YEAR,
            le=analytics_constants.MAX_ANALYTICS_YEAR,
            description="Calendar year to review (defaults to current UTC year)",
        ),
    ] = None,
) -> analytics_schema.RewindResponse:
    """Return a Year-in-Review summary with yearly totals, sport breakdowns, highlights, and peak fitness."""
    resolved_year = year if year is not None else datetime.now(UTC).year
    return analytics_service.get_rewind(token_user_id, db, year=resolved_year)


@router.post(
    "/recompute",
    response_model=analytics_schema.RecomputeResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def recompute_analytics(
    request: Request,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> analytics_schema.RecomputeResponse:
    """Idempotently recompute analytics, best efforts, and segment matches for all of the user's activities."""
    return analytics_service.recompute_user_analytics(token_user_id, db)
