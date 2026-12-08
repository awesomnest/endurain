"""Constants and enumerations for the analytics module."""

from enum import StrEnum


class SportCategory(StrEnum):
    """High-level sport grouping used across analytics metrics and filters.

    Attributes:
        RUN: Running and trail/track/treadmill running activities.
        RIDE: Road, gravel, MTB, indoor, virtual, and e-bike cycling activities.
        SWIM: Lap and open-water swimming activities.
        WALK: Walking and hiking activities.
        OTHER: All other activity types.
    """

    RUN = "run"
    RIDE = "ride"
    SWIM = "swim"
    WALK = "walk"
    OTHER = "other"


class SportCategoryFilter(StrEnum):
    """Sport filter accepted by analytics query endpoints.

    Attributes:
        ALL: Include all sport categories.
        RUN: Running activities only.
        RIDE: Cycling activities only.
        SWIM: Swimming activities only.
        WALK: Walking and hiking activities only.
        OTHER: Other sport types only.
    """

    ALL = "all"
    RUN = "run"
    RIDE = "ride"
    SWIM = "swim"
    WALK = "walk"
    OTHER = "other"


class StressSource(StrEnum):
    """Primary physiological stream used to compute an activity's stress score.

    Attributes:
        POWER: Cycling power stress score (PSS/TSS).
        HR: Heart-rate stress score (HRSS).
        PACE: Running pace stress score (rTSS).
        DURATION: Duration-based fallback when no sensor streams are present.
    """

    POWER = "power"
    HR = "hr"
    PACE = "pace"
    DURATION = "duration"


class FormZone(StrEnum):
    """Elevate-style training form classification derived from TSB (CTL - ATL).

    Attributes:
        OVERLOAD: Deep fatigue (TSB < -30).
        OPTIMAL: Productive training zone (-30 <= TSB < -10).
        NEUTRAL: Maintenance / grey zone (-10 <= TSB <= 5).
        FRESH: Tapered / race-ready (5 < TSB <= 25).
        TRANSITION: Detraining / extended rest (TSB > 25).
    """

    OVERLOAD = "overload"
    OPTIMAL = "optimal"
    NEUTRAL = "neutral"
    FRESH = "fresh"
    TRANSITION = "transition"


class ZoneMetric(StrEnum):
    """Physiological metric for zone time distribution queries.

    Attributes:
        HR: Heart-rate zones (5 zones).
        POWER: Power zones (7 Coggan zones).
        PACE: Running pace zones (5 zones).
    """

    HR = "hr"
    POWER = "power"
    PACE = "pace"


class YearProgressionMetric(StrEnum):
    """Cumulative metric tracked in year-over-year progression curves.

    Attributes:
        DISTANCE: Cumulative distance in meters.
        TIME: Cumulative moving time in seconds.
        ELAPSED_TIME: Cumulative elapsed wall-clock time in seconds.
        ELEVATION: Cumulative elevation gain in meters.
        ELEVATION_LOSS: Cumulative elevation loss in meters.
        COUNT: Cumulative activity count.
        STRESS: Cumulative training stress score.
        CALORIES: Cumulative estimated energy burned in kilocalories.
    """

    DISTANCE = "distance"
    TIME = "time"
    ELAPSED_TIME = "elapsed_time"
    ELEVATION = "elevation"
    ELEVATION_LOSS = "elevation_loss"
    COUNT = "count"
    STRESS = "stress"
    CALORIES = "calories"


#: Default physiological thresholds applied when an athlete has no configured settings.
DEFAULT_MAX_HR: int = 190
DEFAULT_RESTING_HR: int = 60
DEFAULT_LTHR: int = 170
DEFAULT_FTP_WATTS: int = 200
DEFAULT_RUNNING_THRESHOLD_PACE_SEC_KM: int = 300

#: Exponential moving average time constants (in days) for fitness (CTL) and fatigue (ATL).
CTL_TIME_CONSTANT_DAYS: float = 42.0
ATL_TIME_CONSTANT_DAYS: float = 7.0

#: Banister TRIMP exponential weighting factor.
TRIMP_EXPONENTIAL_FACTOR: float = 1.92
TRIMP_COEFFICIENT: float = 0.64

#: Fallback stress score per hour when no power, HR, or pace data exist.
DURATION_FALLBACK_STRESS_PER_HOUR: float = 50.0

#: Maximum interval gap in seconds counted as continuous active sampling.
MAX_ACTIVE_GAP_SECONDS: float = 30.0

#: Running distance targets for best-effort extraction (effort_key, meters).
RUN_DISTANCE_EFFORTS: tuple[tuple[str, float], ...] = (
    ("400m", 400.0),
    ("1k", 1000.0),
    ("5k", 5000.0),
    ("10k", 10000.0),
    ("half_marathon", 21097.5),
    ("marathon", 42195.0),
)

#: Cycling distance targets for best-effort extraction (effort_key, meters).
RIDE_DISTANCE_EFFORTS: tuple[tuple[str, float], ...] = (
    ("ride_10k", 10000.0),
    ("ride_20k", 20000.0),
    ("ride_40k", 40000.0),
    ("ride_100k", 100000.0),
)

#: Rolling power duration targets for best-effort extraction (effort_key, seconds).
POWER_DURATION_EFFORTS: tuple[tuple[str, int], ...] = (
    ("power_1m", 60),
    ("power_5m", 300),
    ("power_20m", 1200),
    ("power_60m", 3600),
)

#: Proximity threshold in meters for private segment start/mid/end matching.
SEGMENT_MATCH_TOLERANCE_M: float = 40.0

#: Default Douglas-Peucker simplification tolerance in decimal degrees (~15m).
SIMPLIFY_TOLERANCE_DEG: float = 0.00015

#: Batch size when paging a user's activities through the activities integration surface.
ACTIVITY_FETCH_BATCH_SIZE: int = 200

#: Earliest calendar year accepted by analytics endpoints.
MIN_ANALYTICS_YEAR: int = 1970

#: Latest calendar year accepted by analytics endpoints.
MAX_ANALYTICS_YEAR: int = 2100

#: Earth mean radius in meters for Haversine calculations.
EARTH_RADIUS_M: float = 6_371_000.0
