"""Pydantic request and response schemas for the analytics module."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

import core.pagination as core_pagination
import modules.activities.activity.schema as activity_schema
import modules.analytics.constants as analytics_constants


class ZoneBound(BaseModel):
    """Single physiological training zone threshold range.

    Attributes:
        name: Optional human-readable zone label.
        min: Lower inclusive threshold bound (None means unbounded below).
        max: Upper exclusive threshold bound (None means unbounded above).
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=64, description="Optional label for the zone")
    min: float | None = Field(default=None, description="Inclusive lower bound in the metric's native unit")
    max: float | None = Field(default=None, description="Exclusive upper bound in the metric's native unit")


class AthleteSettingsCreate(BaseModel):
    """Request body to create an effective-dated athlete threshold profile.

    Attributes:
        effective_from: Calendar date from which these thresholds apply.
        max_hr: Maximum heart rate in beats per minute.
        resting_hr: Resting heart rate in beats per minute.
        lthr: Optional lactate threshold heart rate in beats per minute.
        ftp_watts: Optional functional threshold power in watts.
        running_threshold_pace_sec_km: Optional running threshold pace in seconds per kilometer.
        weight_kg: Optional body weight in kilograms.
        hr_zones_json: Optional custom heart-rate zones.
        power_zones_json: Optional custom power zones.
        pace_zones_json: Optional custom pace zones.
    """

    model_config = ConfigDict(extra="forbid")

    effective_from: date = Field(description="Calendar date from which these settings take effect")
    max_hr: StrictInt = Field(ge=100, le=250, description="Maximum heart rate in beats per minute")
    resting_hr: StrictInt = Field(ge=25, le=150, description="Resting heart rate in beats per minute")
    lthr: StrictInt | None = Field(
        default=None,
        ge=80,
        le=240,
        description="Lactate threshold heart rate in beats per minute",
    )
    ftp_watts: StrictInt | None = Field(
        default=None,
        ge=50,
        le=1000,
        description="Functional threshold power in watts",
    )
    running_threshold_pace_sec_km: StrictInt | None = Field(
        default=None,
        ge=120,
        le=900,
        description="Running threshold pace in seconds per kilometer",
    )
    weight_kg: float | None = Field(
        default=None,
        ge=20.0,
        le=300.0,
        description="Athlete body weight in kilograms",
    )
    hr_zones_json: list[ZoneBound] | None = Field(default=None, description="Custom heart-rate zones in bpm")
    power_zones_json: list[ZoneBound] | None = Field(default=None, description="Custom power zones in watts")
    pace_zones_json: list[ZoneBound] | None = Field(default=None, description="Custom pace zones in seconds per km")

    @model_validator(mode="after")
    def _validate_hr_order(self) -> "AthleteSettingsCreate":
        """Ensure heart-rate thresholds are physiologically ordered."""
        if self.resting_hr >= self.max_hr:
            raise ValueError("resting_hr must be lower than max_hr")
        if self.lthr is not None and not (self.resting_hr < self.lthr <= self.max_hr):
            raise ValueError("lthr must be greater than resting_hr and at most max_hr")
        return self


class AthleteSettingsUpdate(BaseModel):
    """Full-replacement request body for ``PUT /analytics/athlete-settings/{settings_id}``.

    Every field is required so a ``PUT`` states the complete resource representation.

    Attributes:
        effective_from: Calendar date from which these thresholds apply.
        max_hr: Maximum heart rate in beats per minute.
        resting_hr: Resting heart rate in beats per minute.
        lthr: Lactate threshold heart rate in beats per minute, or null to clear.
        ftp_watts: Functional threshold power in watts, or null to clear.
        running_threshold_pace_sec_km: Running threshold pace in seconds per kilometer, or null to clear.
        weight_kg: Body weight in kilograms, or null to clear.
        hr_zones_json: Custom heart-rate zones, or null to use defaults.
        power_zones_json: Custom power zones, or null to use defaults.
        pace_zones_json: Custom pace zones, or null to use defaults.
    """

    model_config = ConfigDict(extra="forbid")

    effective_from: date = Field(description="Calendar date from which these settings take effect")
    max_hr: StrictInt = Field(ge=100, le=250, description="Maximum heart rate in beats per minute")
    resting_hr: StrictInt = Field(ge=25, le=150, description="Resting heart rate in beats per minute")
    lthr: StrictInt | None = Field(
        ge=80,
        le=240,
        description="Lactate threshold heart rate in beats per minute",
    )
    ftp_watts: StrictInt | None = Field(
        ge=50,
        le=1000,
        description="Functional threshold power in watts",
    )
    running_threshold_pace_sec_km: StrictInt | None = Field(
        ge=120,
        le=900,
        description="Running threshold pace in seconds per kilometer",
    )
    weight_kg: float | None = Field(
        ge=20.0,
        le=300.0,
        description="Athlete body weight in kilograms",
    )
    hr_zones_json: list[ZoneBound] | None = Field(description="Custom heart-rate zones in bpm")
    power_zones_json: list[ZoneBound] | None = Field(description="Custom power zones in watts")
    pace_zones_json: list[ZoneBound] | None = Field(description="Custom pace zones in seconds per km")

    @model_validator(mode="after")
    def _validate_hr_order(self) -> "AthleteSettingsUpdate":
        """Ensure heart-rate thresholds are physiologically ordered."""
        if self.resting_hr >= self.max_hr:
            raise ValueError("resting_hr must be lower than max_hr")
        if self.lthr is not None and not (self.resting_hr < self.lthr <= self.max_hr):
            raise ValueError("lthr must be greater than resting_hr and at most max_hr")
        return self


class AthleteSettingsRead(BaseModel):
    """Serialized effective-dated athlete threshold profile.

    Attributes:
        id: Unique settings identifier.
        user_id: Owning user identifier.
        effective_from: Calendar date from which these settings apply.
        max_hr: Maximum heart rate in beats per minute.
        resting_hr: Resting heart rate in beats per minute.
        lthr: Lactate threshold heart rate in beats per minute.
        ftp_watts: Functional threshold power in watts.
        running_threshold_pace_sec_km: Running threshold pace in seconds per kilometer.
        weight_kg: Athlete body weight in kilograms.
        hr_zones_json: Custom heart-rate zone definitions, if configured.
        power_zones_json: Custom power zone definitions, if configured.
        pace_zones_json: Custom pace zone definitions, if configured.
        version: Optimistic-concurrency version surfaced as ETag.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    user_id: uuid.UUID
    effective_from: date
    max_hr: StrictInt = Field(description="Maximum heart rate in beats per minute")
    resting_hr: StrictInt = Field(description="Resting heart rate in beats per minute")
    lthr: StrictInt | None = Field(default=None, description="Lactate threshold heart rate in beats per minute")
    ftp_watts: StrictInt | None = Field(default=None, description="Functional threshold power in watts")
    running_threshold_pace_sec_km: StrictInt | None = Field(
        default=None,
        description="Running threshold pace in seconds per kilometer",
    )
    weight_kg: float | None = Field(default=None, description="Athlete body weight in kilograms")
    hr_zones_json: list[ZoneBound] | None = None
    power_zones_json: list[ZoneBound] | None = None
    pace_zones_json: list[ZoneBound] | None = None
    version: StrictInt = Field(default=1, ge=1, description="Optimistic-concurrency counter, also sent as the ETag")


#: Paginated envelope for athlete threshold profiles.
AthleteSettingsPage = core_pagination.Page[AthleteSettingsRead]


class ActivityAnalyticsRead(BaseModel):
    """Computed physiological analytics and route summary for a single activity.

    Attributes:
        id: Analytics row identifier.
        activity_id: Parent activity identifier.
        user_id: Owning user identifier.
        activity_date: Calendar date of the activity.
        activity_type: Sport type enum.
        sport_category: High-level sport category.
        distance_m: Activity distance in meters.
        moving_time_s: Active moving time in seconds.
        elapsed_time_s: Total elapsed wall-clock time in seconds.
        elevation_gain_m: Elevation gain in meters.
        elevation_loss_m: Elevation loss in meters.
        calories: Estimated energy burned in kilocalories.
        trimp: Banister TRIMP score.
        hrss: Heart Rate Stress Score.
        pss: Power Stress Score (TSS).
        rtss: Running Training Stress Score.
        stress_score: Selected primary training stress score.
        stress_source: Sensor stream that produced stress_score.
        intensity_factor: Intensity factor relative to threshold.
        hr_zones_seconds: Time in seconds spent in each HR zone.
        power_zones_seconds: Time in seconds spent in each power zone.
        pace_zones_seconds: Time in seconds spent in each pace zone.
        simplified_polyline: Google-encoded simplified GPS route.
        min_lat: Minimum route latitude in decimal degrees.
        max_lat: Maximum route latitude in decimal degrees.
        min_lon: Minimum route longitude in decimal degrees.
        max_lon: Maximum route longitude in decimal degrees.
        computed_at: UTC timestamp when analytics were computed.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    activity_id: uuid.UUID
    user_id: uuid.UUID
    activity_date: date
    activity_type: activity_schema.StoredActivityType
    sport_category: analytics_constants.SportCategory
    distance_m: float = Field(ge=0.0, description="Total distance in meters")
    moving_time_s: float = Field(ge=0.0, description="Active moving time in seconds")
    elapsed_time_s: float = Field(default=0.0, ge=0.0, description="Total elapsed wall-clock time in seconds")
    elevation_gain_m: float = Field(ge=0.0, description="Total elevation gain in meters")
    elevation_loss_m: float = Field(default=0.0, ge=0.0, description="Total elevation loss in meters")
    calories: float = Field(default=0.0, ge=0.0, description="Estimated energy burned in kilocalories")
    trimp: float | None = Field(default=None, description="Banister TRIMP score (dimensionless)")
    hrss: float | None = Field(default=None, description="Heart Rate Stress Score (100 per hour at LTHR)")
    pss: float | None = Field(default=None, description="Power Stress Score / TSS (100 per hour at FTP)")
    rtss: float | None = Field(default=None, description="Running Training Stress Score (100 per hour at threshold)")
    stress_score: float = Field(ge=0.0, description="Selected primary training stress score")
    stress_source: analytics_constants.StressSource
    intensity_factor: float | None = Field(
        default=None,
        description="Intensity factor ratio relative to threshold (dimensionless)",
    )
    hr_zones_seconds: list[float] | None = Field(default=None, description="Time spent per HR zone in seconds")
    power_zones_seconds: list[float] | None = Field(default=None, description="Time spent per power zone in seconds")
    pace_zones_seconds: list[float] | None = Field(default=None, description="Time spent per pace zone in seconds")
    simplified_polyline: str | None = Field(default=None, description="Google-encoded simplified GPS polyline")
    min_lat: float | None = Field(default=None, description="Minimum latitude in decimal degrees")
    max_lat: float | None = Field(default=None, description="Maximum latitude in decimal degrees")
    min_lon: float | None = Field(default=None, description="Minimum longitude in decimal degrees")
    max_lon: float | None = Field(default=None, description="Maximum longitude in decimal degrees")
    computed_at: datetime


class FitnessTrendPoint(BaseModel):
    """Single day in the CTL/ATL/TSB fitness trend curve.

    Attributes:
        date: Calendar date.
        stress_score: Total training stress accumulated on this date.
        ctl: Chronic Training Load (42-day exponential moving average).
        atl: Acute Training Load (7-day exponential moving average).
        tsb: Training Stress Balance (CTL minus ATL).
        form_zone: Elevate form classification derived from TSB.
    """

    model_config = ConfigDict(extra="forbid")

    date: date
    stress_score: float = Field(ge=0.0, description="Daily training stress score")
    ctl: float = Field(description="Chronic Training Load (42-day EMA of stress score)")
    atl: float = Field(description="Acute Training Load (7-day EMA of stress score)")
    tsb: float = Field(description="Training Stress Balance (CTL minus ATL)")
    form_zone: analytics_constants.FormZone


class FitnessTrendResponse(BaseModel):
    """Fitness, fatigue, and form trend over a date window.

    Attributes:
        start_date: First calendar date in the returned series.
        end_date: Final calendar date in the returned series.
        sport_category: Applied sport filter.
        current_ctl: Latest CTL value.
        current_atl: Latest ATL value.
        current_tsb: Latest TSB value.
        current_form_zone: Latest Elevate form classification.
        points: Chronological daily trend points.
    """

    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    sport_category: analytics_constants.SportCategoryFilter
    current_ctl: float = Field(description="Most recent Chronic Training Load (42-day EMA)")
    current_atl: float = Field(description="Most recent Acute Training Load (7-day EMA)")
    current_tsb: float = Field(description="Most recent Training Stress Balance (CTL minus ATL)")
    current_form_zone: analytics_constants.FormZone
    points: list[FitnessTrendPoint]


class ZoneDistributionBucket(BaseModel):
    """Aggregated time spent in one training zone.

    Attributes:
        zone: 1-based zone index.
        label: Human-readable zone name.
        min_value: Inclusive lower threshold in native units, if bounded.
        max_value: Exclusive upper threshold in native units, if bounded.
        seconds: Total time accumulated in this zone in seconds.
        percentage: Share of total zoned time (0-100).
    """

    model_config = ConfigDict(extra="forbid")

    zone: StrictInt = Field(ge=1, description="1-based training zone number")
    label: str
    min_value: float | None = Field(default=None, description="Inclusive lower threshold in metric units")
    max_value: float | None = Field(default=None, description="Exclusive upper threshold in metric units")
    seconds: float = Field(ge=0.0, description="Total time in this zone in seconds")
    percentage: float = Field(ge=0.0, le=100.0, description="Percentage share of total zoned time (0-100)")


class WeeklyZoneBucket(BaseModel):
    """Aggregated training time per zone for one ISO week.

    Attributes:
        week_start: ISO Monday calendar date starting the week.
        zones: Time in seconds per zone keyed by ``z1``..``zN``.
        total_seconds: Total zoned time accumulated during this week in seconds.
    """

    model_config = ConfigDict(extra="forbid")

    week_start: date = Field(description="ISO Monday calendar date starting this week")
    zones: dict[str, float] = Field(description="Time in seconds per zone keyed by z1..zN")
    total_seconds: float = Field(ge=0.0, description="Total zoned time accumulated in this week in seconds")


class ZoneDistributionResponse(BaseModel):
    """Aggregated training time across physiological zones.

    Attributes:
        metric: Metric whose zones are reported (hr, power, or pace).
        sport_category: Applied sport filter.
        days: Lookback window length in days.
        total_seconds: Total seconds accumulated across all zones.
        zones: Ordered per-zone time buckets.
        weekly: Chronological per-week zone time breakdowns grouped by ISO Monday.
    """

    model_config = ConfigDict(extra="forbid")

    metric: analytics_constants.ZoneMetric
    sport_category: analytics_constants.SportCategoryFilter
    days: StrictInt = Field(ge=1, description="Lookback window in days")
    total_seconds: float = Field(ge=0.0, description="Total zoned time in seconds")
    zones: list[ZoneDistributionBucket]
    weekly: list[WeeklyZoneBucket] = Field(
        default_factory=list,
        description="Chronological weekly zone breakdowns grouped by ISO Monday",
    )


class YearProgressionPoint(BaseModel):
    """Cumulative metric value at one day of a calendar year.

    Attributes:
        day_of_year: 1-based ordinal day of the year (1..366).
        cumulative_value: Cumulative metric total up to this day.
    """

    model_config = ConfigDict(extra="forbid")

    day_of_year: StrictInt = Field(ge=1, le=366, description="1-based day of the calendar year")
    cumulative_value: float = Field(ge=0.0, description="Cumulative metric total in the metric's native unit")


class YearProgressionSeries(BaseModel):
    """Cumulative progression curve for a single calendar year.

    Attributes:
        year: Calendar year.
        total_value: Final cumulative value for the year.
        points: Ordered progression points for days with changes (plus start/end).
    """

    model_config = ConfigDict(extra="forbid")

    year: StrictInt = Field(ge=analytics_constants.MIN_ANALYTICS_YEAR, description="Calendar year")
    total_value: float = Field(ge=0.0, description="Total accumulated value for the year in native units")
    points: list[YearProgressionPoint]


class YearProgressionsResponse(BaseModel):
    """Multi-year cumulative progression comparison.

    Attributes:
        metric: Metric being accumulated.
        sport_category: Applied sport filter.
        years: Per-year progression series ordered chronologically.
    """

    model_config = ConfigDict(extra="forbid")

    metric: analytics_constants.YearProgressionMetric
    sport_category: analytics_constants.SportCategoryFilter
    years: list[YearProgressionSeries]


class BestEffortRead(BaseModel):
    """Serialized best distance or peak power effort from one activity.

    Attributes:
        id: Best effort row identifier.
        activity_id: Parent activity identifier.
        user_id: Owning user identifier.
        sport_category: Sport category.
        effort_key: Effort identifier (e.g., 5k, power_20m).
        elapsed_seconds: Effort duration in seconds.
        average_power: Average power in watts during the effort, if recorded.
        distance_m: Effort distance in meters.
        achieved_at: UTC timestamp when the effort was achieved.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    activity_id: uuid.UUID
    user_id: uuid.UUID
    sport_category: analytics_constants.SportCategory
    effort_key: str
    elapsed_seconds: float = Field(gt=0.0, description="Elapsed effort duration in seconds")
    average_power: float | None = Field(default=None, description="Average power output in watts")
    distance_m: float = Field(ge=0.0, description="Effort distance in meters")
    achieved_at: datetime


class BestEffortRecord(BaseModel):
    """All-time personal record and recent progression for one effort target.

    Attributes:
        sport_category: Sport category of the effort.
        effort_key: Effort identifier (e.g., 5k, power_20m).
        best: Personal record effort.
        history: Top efforts ordered from best to slowest/lowest.
    """

    model_config = ConfigDict(extra="forbid")

    sport_category: analytics_constants.SportCategory
    effort_key: str
    best: BestEffortRead
    history: list[BestEffortRead]


class BestEffortsResponse(BaseModel):
    """Personal records grouped by sport and effort key.

    Attributes:
        sport_category: Applied sport filter.
        records: Personal record entries.
    """

    model_config = ConfigDict(extra="forbid")

    sport_category: analytics_constants.SportCategoryFilter
    records: list[BestEffortRecord]


class HeatmapTrack(BaseModel):
    """Simplified encoded GPS route for map heatmap rendering.

    Attributes:
        activity_id: Parent activity identifier.
        activity_date: Calendar date of the activity.
        sport_category: Sport category.
        polyline: Google-encoded simplified GPS polyline.
        min_lat: Minimum latitude in decimal degrees.
        max_lat: Maximum latitude in decimal degrees.
        min_lon: Minimum longitude in decimal degrees.
        max_lon: Maximum longitude in decimal degrees.
    """

    model_config = ConfigDict(extra="forbid")

    activity_id: uuid.UUID
    activity_date: date
    sport_category: analytics_constants.SportCategory
    polyline: str
    min_lat: float = Field(description="Minimum latitude in decimal degrees")
    max_lat: float = Field(description="Maximum latitude in decimal degrees")
    min_lon: float = Field(description="Minimum longitude in decimal degrees")
    max_lon: float = Field(description="Maximum longitude in decimal degrees")


class HeatmapResponse(BaseModel):
    """Collection of simplified GPS tracks for heatmap rendering.

    Attributes:
        sport_category: Applied sport filter.
        track_count: Number of tracks returned.
        tracks: Encoded GPS polylines matching the query bounds.
    """

    model_config = ConfigDict(extra="forbid")

    sport_category: analytics_constants.SportCategoryFilter
    track_count: StrictInt = Field(ge=0, description="Number of simplified tracks returned")
    tracks: list[HeatmapTrack]


class PrivateSegmentCreate(BaseModel):
    """Request body to carve a private segment from an activity's GPS stream.

    Attributes:
        activity_id: Source activity identifier.
        name: Segment name.
        description: Optional segment notes.
        start_index: 0-based inclusive start waypoint index in the activity's map stream.
        end_index: 0-based inclusive end waypoint index in the activity's map stream.
    """

    model_config = ConfigDict(extra="forbid")

    activity_id: uuid.UUID = Field(description="Source activity ID to carve the segment from")
    name: str = Field(min_length=1, max_length=200, description="Segment display name")
    description: str | None = Field(default=None, max_length=1000, description="Optional segment notes")
    start_index: StrictInt = Field(ge=0, description="0-based start waypoint index in the map stream")
    end_index: StrictInt = Field(gt=0, description="0-based end waypoint index in the map stream")

    @model_validator(mode="after")
    def _validate_index_order(self) -> "PrivateSegmentCreate":
        """Ensure end_index is strictly greater than start_index."""
        if self.end_index <= self.start_index:
            raise ValueError("end_index must be greater than start_index")
        return self


class PrivateSegmentRead(BaseModel):
    """Serialized private GPS segment.

    Attributes:
        id: Segment identifier.
        user_id: Owning user identifier.
        name: Segment name.
        description: Optional notes.
        sport_category: Sport category.
        source_activity_id: Activity from which the segment was created.
        distance_m: Segment length in meters.
        elevation_gain_m: Segment elevation gain in meters.
        polyline: Google-encoded GPS polyline.
        start_lat: Start latitude in decimal degrees.
        start_lon: Start longitude in decimal degrees.
        end_lat: End latitude in decimal degrees.
        end_lon: End longitude in decimal degrees.
        min_lat: Bounding box minimum latitude in decimal degrees.
        max_lat: Bounding box maximum latitude in decimal degrees.
        min_lon: Bounding box minimum longitude in decimal degrees.
        max_lon: Bounding box maximum longitude in decimal degrees.
        created_at: UTC creation timestamp.
        version: Optimistic-concurrency version surfaced as ETag.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    description: str | None = None
    sport_category: analytics_constants.SportCategory
    source_activity_id: uuid.UUID | None = None
    distance_m: float = Field(ge=0.0, description="Segment distance in meters")
    elevation_gain_m: float = Field(ge=0.0, description="Segment elevation gain in meters")
    polyline: str
    start_lat: float = Field(description="Start latitude in decimal degrees")
    start_lon: float = Field(description="Start longitude in decimal degrees")
    end_lat: float = Field(description="End latitude in decimal degrees")
    end_lon: float = Field(description="End longitude in decimal degrees")
    min_lat: float = Field(description="Minimum bounding latitude in decimal degrees")
    max_lat: float = Field(description="Maximum bounding latitude in decimal degrees")
    min_lon: float = Field(description="Minimum bounding longitude in decimal degrees")
    max_lon: float = Field(description="Maximum bounding longitude in decimal degrees")
    created_at: datetime
    version: StrictInt = Field(default=1, ge=1, description="Optimistic-concurrency counter, also sent as the ETag")


#: Paginated envelope for private segments.
PrivateSegmentPage = core_pagination.Page[PrivateSegmentRead]


class SegmentEffortRead(BaseModel):
    """Serialized matched traversal of a private segment.

    Attributes:
        id: Segment effort identifier.
        segment_id: Matched private segment identifier.
        activity_id: Activity containing this traversal.
        user_id: Owning user identifier.
        elapsed_seconds: Total elapsed traversal time in seconds.
        moving_seconds: Active moving traversal time in seconds.
        average_hr: Average heart rate in bpm during the traversal.
        average_power: Average power in watts during the traversal.
        average_speed: Average speed in m/s during the traversal.
        achieved_at: UTC timestamp when the traversal occurred.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    segment_id: uuid.UUID
    activity_id: uuid.UUID
    user_id: uuid.UUID
    elapsed_seconds: float = Field(gt=0.0, description="Elapsed traversal time in seconds")
    moving_seconds: float = Field(ge=0.0, description="Moving traversal time in seconds")
    average_hr: float | None = Field(default=None, description="Average heart rate in beats per minute")
    average_power: float | None = Field(default=None, description="Average power output in watts")
    average_speed: float | None = Field(default=None, description="Average speed in meters per second")
    achieved_at: datetime


#: Paginated envelope for segment efforts.
SegmentEffortPage = core_pagination.Page[SegmentEffortRead]


class SegmentRematchResponse(BaseModel):
    """Result of rematching a private segment across historical activities.

    Attributes:
        segment_id: Rematched segment identifier.
        efforts_matched: Number of matched efforts recorded.
    """

    model_config = ConfigDict(extra="forbid")

    segment_id: uuid.UUID
    efforts_matched: StrictInt = Field(ge=0, description="Number of historical segment efforts matched")


class EddingtonHistogramBin(BaseModel):
    """Single integer-kilometer threshold bin in the Eddington histogram.

    Attributes:
        distance_km: Integer kilometer threshold.
        days_completed: Count of days reaching at least ``distance_km`` kilometers.
        days_needed: Additional days needed to satisfy ``days_completed >= distance_km``.
    """

    model_config = ConfigDict(extra="forbid")

    distance_km: StrictInt = Field(ge=1, description="Daily distance threshold in kilometers")
    days_completed: StrictInt = Field(ge=0, description="Number of days reaching at least this distance")
    days_needed: StrictInt = Field(ge=0, description="Additional days needed to achieve this threshold")


class EddingtonResponse(BaseModel):
    """Eddington number summary and progression histogram.

    Attributes:
        sport_category: Applied sport filter.
        eddington_number: Largest E such that at least E days reached >= E km.
        days_needed_for_next: Additional days of >= E + 1 km needed to reach E + 1.
        total_active_days: Total calendar days with positive distance in this sport.
        histogram: Distance threshold bins around the current Eddington number.
    """

    model_config = ConfigDict(extra="forbid")

    sport_category: analytics_constants.SportCategoryFilter
    eddington_number: StrictInt = Field(ge=0, description="Eddington number in kilometers")
    days_needed_for_next: StrictInt = Field(ge=1, description="Days needed to reach the next Eddington number")
    total_active_days: StrictInt = Field(ge=0, description="Total calendar days with recorded distance")
    histogram: list[EddingtonHistogramBin]


class CalendarDaySummary(BaseModel):
    """Aggregated activity totals for a single calendar day.

    Attributes:
        date: Calendar date.
        activity_count: Number of activities on this day.
        distance_m: Total distance in meters.
        moving_time_s: Total moving time in seconds.
        elevation_gain_m: Total elevation gain in meters.
        stress_score: Total training stress score.
        sports: Distinct sport categories performed on this day.
    """

    model_config = ConfigDict(extra="forbid")

    date: date
    activity_count: StrictInt = Field(ge=0, description="Number of activities completed on this day")
    distance_m: float = Field(ge=0.0, description="Total daily distance in meters")
    moving_time_s: float = Field(ge=0.0, description="Total daily moving time in seconds")
    elevation_gain_m: float = Field(ge=0.0, description="Total daily elevation gain in meters")
    stress_score: float = Field(ge=0.0, description="Total daily training stress score")
    sports: list[analytics_constants.SportCategory]


class CalendarResponse(BaseModel):
    """Yearly activity calendar heatmap and streak summary.

    Attributes:
        year: Calendar year.
        sport_category: Applied sport filter.
        active_days: Number of days with at least one activity in this year.
        longest_streak_days: Longest consecutive active-day streak in this year.
        current_streak_days: Consecutive active-day streak ending at the latest active day in the year.
        days: Active calendar day summaries ordered chronologically.
    """

    model_config = ConfigDict(extra="forbid")

    year: StrictInt = Field(ge=analytics_constants.MIN_ANALYTICS_YEAR, description="Calendar year")
    sport_category: analytics_constants.SportCategoryFilter
    active_days: StrictInt = Field(ge=0, description="Number of active calendar days in the year")
    longest_streak_days: StrictInt = Field(ge=0, description="Longest consecutive active-day streak in days")
    current_streak_days: StrictInt = Field(ge=0, description="Current consecutive active-day streak in days")
    days: list[CalendarDaySummary]


class RewindSportBreakdown(BaseModel):
    """Per-sport yearly totals for the Year-in-Review summary.

    Attributes:
        sport_category: Sport category.
        activity_count: Number of activities in this sport.
        distance_m: Total distance in meters.
        moving_time_s: Total moving time in seconds.
        elevation_gain_m: Total elevation gain in meters.
        stress_score: Total training stress score.
    """

    model_config = ConfigDict(extra="forbid")

    sport_category: analytics_constants.SportCategory
    activity_count: StrictInt = Field(ge=0, description="Activity count in this sport")
    distance_m: float = Field(ge=0.0, description="Total distance in meters")
    moving_time_s: float = Field(ge=0.0, description="Total moving time in seconds")
    elevation_gain_m: float = Field(ge=0.0, description="Total elevation gain in meters")
    stress_score: float = Field(ge=0.0, description="Total training stress score")


class RewindHighlight(BaseModel):
    """Standout activity highlight for Year-in-Review.

    Attributes:
        activity_id: Highlighted activity identifier.
        activity_date: Calendar date of the activity.
        sport_category: Sport category.
        value: Highlight metric value in its native unit (meters or stress score).
    """

    model_config = ConfigDict(extra="forbid")

    activity_id: uuid.UUID
    activity_date: date
    sport_category: analytics_constants.SportCategory
    value: float = Field(ge=0.0, description="Highlight metric value in meters or stress score")


class RewindMonthlySummary(BaseModel):
    """Per-month activity totals for the Year-in-Review summary.

    Attributes:
        month: 1-based calendar month number (1..12).
        activity_count: Number of activities completed in this month.
        distance_m: Total distance in meters.
        moving_time_s: Total moving time in seconds.
        elevation_gain_m: Total elevation gain in meters.
        stress_score: Total training stress score.
    """

    model_config = ConfigDict(extra="forbid")

    month: StrictInt = Field(ge=1, le=12, description="1-based calendar month number (1-12)")
    activity_count: StrictInt = Field(ge=0, description="Activity count in this month")
    distance_m: float = Field(ge=0.0, description="Total distance in this month in meters")
    moving_time_s: float = Field(ge=0.0, description="Total moving time in this month in seconds")
    elevation_gain_m: float = Field(ge=0.0, description="Total elevation gain in this month in meters")
    stress_score: float = Field(ge=0.0, description="Total training stress score in this month")


class RewindResponse(BaseModel):
    """Year-in-Review comprehensive yearly summary.

    Attributes:
        year: Calendar year summarized.
        total_activities: Total number of activities in the year.
        total_distance_m: Total distance in meters.
        total_moving_time_s: Total moving time in seconds.
        total_elevation_gain_m: Total elevation gain in meters.
        total_stress_score: Total training stress score.
        active_days: Distinct calendar days with at least one activity.
        longest_streak_days: Longest consecutive active-day streak in days.
        most_active_month: 1-based month number (1..12) with the most activities, or None.
        by_sport: Per-sport breakdown sorted by moving time descending.
        monthly: Per-month calendar totals for all 12 months (1..12).
        longest_distance_activity: Activity with the greatest distance in meters.
        biggest_climb_activity: Activity with the greatest elevation gain in meters.
        hardest_effort_activity: Activity with the highest stress score.
        peak_ctl: Highest CTL reached during the year.
        eddington_run_km: Yearly running Eddington number in kilometers.
        eddington_ride_km: Yearly cycling Eddington number in kilometers.
        personal_records_count: Number of all-time personal records achieved during the year.
    """

    model_config = ConfigDict(extra="forbid")

    year: StrictInt = Field(ge=analytics_constants.MIN_ANALYTICS_YEAR, description="Calendar year")
    total_activities: StrictInt = Field(ge=0, description="Total activity count for the year")
    total_distance_m: float = Field(ge=0.0, description="Total yearly distance in meters")
    total_moving_time_s: float = Field(ge=0.0, description="Total yearly moving time in seconds")
    total_elevation_gain_m: float = Field(ge=0.0, description="Total yearly elevation gain in meters")
    total_stress_score: float = Field(ge=0.0, description="Total yearly training stress score")
    active_days: StrictInt = Field(ge=0, description="Distinct calendar days with activities")
    longest_streak_days: StrictInt = Field(ge=0, description="Longest consecutive active-day streak in days")
    most_active_month: StrictInt | None = Field(
        default=None,
        ge=1,
        le=12,
        description="Calendar month (1-12) with the highest activity count",
    )
    by_sport: list[RewindSportBreakdown]
    monthly: list[RewindMonthlySummary] = Field(
        default_factory=list,
        description="Per-month totals covering all 12 calendar months (1-12)",
    )
    longest_distance_activity: RewindHighlight | None = None
    biggest_climb_activity: RewindHighlight | None = None
    hardest_effort_activity: RewindHighlight | None = None
    peak_ctl: float = Field(ge=0.0, description="Peak Chronic Training Load reached during the year")
    eddington_run_km: StrictInt = Field(ge=0, description="Running Eddington number for the year in kilometers")
    eddington_ride_km: StrictInt = Field(ge=0, description="Cycling Eddington number for the year in kilometers")
    personal_records_count: StrictInt = Field(
        ge=0,
        description="Number of all-time best-effort records achieved in this year",
    )


class RecomputeResponse(BaseModel):
    """Result of recomputing analytics across all of a user's activities.

    Attributes:
        activities_processed: Count of activities whose analytics were computed.
        segments_matched: Total segment efforts matched during recomputation.
    """

    model_config = ConfigDict(extra="forbid")

    activities_processed: StrictInt = Field(ge=0, description="Number of activities processed")
    segments_matched: StrictInt = Field(ge=0, description="Number of segment efforts matched")
