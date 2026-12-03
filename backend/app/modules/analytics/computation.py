"""Pure physiological, geospatial, and statistical computation engine for analytics.

Contains zero database, ORM, HTTP, or logging dependencies so every calculation can be
unit-tested deterministically over plain data structures.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

import modules.activities.activity.constants as activity_constants
import modules.analytics.constants as analytics_constants
import modules.analytics.schema as analytics_schema

_RUN_TYPE_IDS: frozenset[int] = frozenset(activity_constants.ACTIVITY_TYPES_BY_SPORT["run"])
_RIDE_TYPE_IDS: frozenset[int] = frozenset(activity_constants.ACTIVITY_TYPES_BY_SPORT["bike"])
_SWIM_TYPE_IDS: frozenset[int] = frozenset(activity_constants.ACTIVITY_TYPES_BY_SPORT["swim"])
_WALK_TYPE_IDS: frozenset[int] = frozenset(
    activity_constants.ACTIVITY_TYPES_BY_SPORT["walk"] + activity_constants.ACTIVITY_TYPES_BY_SPORT["hike"]
)


@dataclass(frozen=True)
class ResolvedAthleteSettings:
    """Effective physiological thresholds resolved for a specific activity date.

    Attributes:
        max_hr: Maximum heart rate in bpm.
        resting_hr: Resting heart rate in bpm.
        lthr: Lactate threshold heart rate in bpm.
        ftp_watts: Functional threshold power in watts.
        running_threshold_pace_sec_km: Running threshold pace in seconds per kilometer.
        weight_kg: Optional athlete body weight in kilograms.
        hr_zones: Ordered (min, max) HR zone bounds in bpm.
        power_zones: Ordered (min, max) power zone bounds in watts.
        pace_zones: Ordered (min, max) pace zone bounds in seconds per kilometer.
    """

    max_hr: int
    resting_hr: int
    lthr: int
    ftp_watts: int
    running_threshold_pace_sec_km: int
    weight_kg: float | None
    hr_zones: tuple[tuple[float | None, float | None], ...]
    power_zones: tuple[tuple[float | None, float | None], ...]
    pace_zones: tuple[tuple[float | None, float | None], ...]


@dataclass(frozen=True)
class BestEffortCandidate:
    """Pure extracted best-effort record prior to persistence.

    Attributes:
        sport_category: Sport category of the activity.
        effort_key: Effort identifier (e.g., 5k, power_20m).
        elapsed_seconds: Effort duration in seconds.
        average_power: Average power in watts over the effort, if available.
        distance_m: Distance covered in meters.
        achieved_at: UTC timestamp when the effort was achieved.
    """

    sport_category: analytics_constants.SportCategory
    effort_key: str
    elapsed_seconds: float
    average_power: float | None
    distance_m: float
    achieved_at: datetime


@dataclass(frozen=True)
class SegmentMatchResult:
    """Computed metrics for one matched traversal of a private segment.

    Attributes:
        elapsed_seconds: Total wall-clock elapsed time across the segment in seconds.
        moving_seconds: Active moving time across the segment in seconds.
        average_hr: Average heart rate in bpm during the traversal, if available.
        average_power: Average power in watts during the traversal, if available.
        average_speed: Average speed in m/s across the segment.
    """

    elapsed_seconds: float
    moving_seconds: float
    average_hr: float | None
    average_power: float | None
    average_speed: float | None


def map_activity_type_to_sport_category(activity_type: int) -> analytics_constants.SportCategory:
    """Map an Endurain numeric activity type code to an analytics sport category.

    Args:
        activity_type: Numeric Endurain ``ActivityType`` stored code.

    Returns:
        One of ``run``, ``ride``, ``swim``, ``walk``, or ``other``.
    """
    if activity_type in _RUN_TYPE_IDS:
        return analytics_constants.SportCategory.RUN
    if activity_type in _RIDE_TYPE_IDS:
        return analytics_constants.SportCategory.RIDE
    if activity_type in _SWIM_TYPE_IDS:
        return analytics_constants.SportCategory.SWIM
    if activity_type in _WALK_TYPE_IDS:
        return analytics_constants.SportCategory.WALK
    return analytics_constants.SportCategory.OTHER


def default_hr_zone_bounds(lthr: int) -> tuple[tuple[float | None, float | None], ...]:
    """Return 5 standard Friel/Elevate heart-rate zone bounds from LTHR.

    Args:
        lthr: Lactate threshold heart rate in bpm.

    Returns:
        Five ``(low, high)`` bounds in bpm.
    """
    return (
        (None, round(lthr * 0.81, 1)),
        (round(lthr * 0.81, 1), round(lthr * 0.89, 1)),
        (round(lthr * 0.89, 1), round(lthr * 0.94, 1)),
        (round(lthr * 0.94, 1), float(lthr)),
        (float(lthr), None),
    )


def default_power_zone_bounds(ftp_watts: int) -> tuple[tuple[float | None, float | None], ...]:
    """Return 7 standard Coggan power zone bounds from FTP.

    Args:
        ftp_watts: Functional threshold power in watts.

    Returns:
        Seven ``(low, high)`` bounds in watts.
    """
    return (
        (None, round(ftp_watts * 0.55, 1)),
        (round(ftp_watts * 0.55, 1), round(ftp_watts * 0.75, 1)),
        (round(ftp_watts * 0.75, 1), round(ftp_watts * 0.90, 1)),
        (round(ftp_watts * 0.90, 1), round(ftp_watts * 1.05, 1)),
        (round(ftp_watts * 1.05, 1), round(ftp_watts * 1.20, 1)),
        (round(ftp_watts * 1.20, 1), round(ftp_watts * 1.50, 1)),
        (round(ftp_watts * 1.50, 1), None),
    )


def default_pace_zone_bounds(threshold_pace_sec_km: int) -> tuple[tuple[float | None, float | None], ...]:
    """Return 5 running pace zone bounds in seconds per kilometer (Z1 slowest, Z5 fastest).

    Args:
        threshold_pace_sec_km: Threshold pace in seconds per kilometer.

    Returns:
        Five ``(low, high)`` bounds in seconds per kilometer.
    """
    tp = float(threshold_pace_sec_km)
    return (
        (round(tp * 1.29, 1), None),
        (round(tp * 1.14, 1), round(tp * 1.29, 1)),
        (round(tp * 1.06, 1), round(tp * 1.14, 1)),
        (round(tp * 0.99, 1), round(tp * 1.06, 1)),
        (None, round(tp * 0.99, 1)),
    )


def _extract_custom_bounds(
    zones: Sequence[analytics_schema.ZoneBound] | Sequence[Mapping[str, Any]] | None,
) -> tuple[tuple[float | None, float | None], ...] | None:
    """Convert optional custom zone definitions into ``(min, max)`` tuples.

    Args:
        zones: Optional list of ZoneBound models or dicts.

    Returns:
        Tuple of ``(min, max)`` float pairs, or None when empty/unset.
    """
    if not zones:
        return None
    result: list[tuple[float | None, float | None]] = []
    for item in zones:
        if isinstance(item, analytics_schema.ZoneBound):
            result.append((item.min, item.max))
        else:
            raw_min = item.get("min")
            raw_max = item.get("max")
            result.append(
                (
                    float(raw_min) if raw_min is not None else None,
                    float(raw_max) if raw_max is not None else None,
                )
            )
    return tuple(result)


def resolve_athlete_settings(
    settings_list: Sequence[analytics_schema.AthleteSettingsRead],
    activity_date: date,
) -> ResolvedAthleteSettings:
    """Resolve effective athlete thresholds for ``activity_date``.

    Selects the most recent settings record with ``effective_from <= activity_date`` and falls
    back to sensible defaults when no record applies or an optional threshold is omitted.

    Args:
        settings_list: Available athlete settings records for the user.
        activity_date: Calendar date of the activity being analyzed.

    Returns:
        The resolved thresholds and zone bounds.
    """
    applicable = [s for s in settings_list if s.effective_from <= activity_date]
    chosen = max(applicable, key=lambda s: s.effective_from) if applicable else None

    if chosen is None:
        max_hr = analytics_constants.DEFAULT_MAX_HR
        resting_hr = analytics_constants.DEFAULT_RESTING_HR
        lthr = analytics_constants.DEFAULT_LTHR
        ftp_watts = analytics_constants.DEFAULT_FTP_WATTS
        threshold_pace = analytics_constants.DEFAULT_RUNNING_THRESHOLD_PACE_SEC_KM
        weight_kg: float | None = None
        hr_zones = default_hr_zone_bounds(lthr)
        power_zones = default_power_zone_bounds(ftp_watts)
        pace_zones = default_pace_zone_bounds(threshold_pace)
    else:
        max_hr = chosen.max_hr
        resting_hr = chosen.resting_hr
        lthr = chosen.lthr if chosen.lthr is not None else min(max_hr - 1, max(resting_hr + 1, round(max_hr * 0.89)))
        ftp_watts = chosen.ftp_watts if chosen.ftp_watts is not None else analytics_constants.DEFAULT_FTP_WATTS
        threshold_pace = (
            chosen.running_threshold_pace_sec_km
            if chosen.running_threshold_pace_sec_km is not None
            else analytics_constants.DEFAULT_RUNNING_THRESHOLD_PACE_SEC_KM
        )
        weight_kg = chosen.weight_kg
        hr_zones = _extract_custom_bounds(chosen.hr_zones_json) or default_hr_zone_bounds(lthr)
        power_zones = _extract_custom_bounds(chosen.power_zones_json) or default_power_zone_bounds(ftp_watts)
        pace_zones = _extract_custom_bounds(chosen.pace_zones_json) or default_pace_zone_bounds(threshold_pace)

    return ResolvedAthleteSettings(
        max_hr=max_hr,
        resting_hr=resting_hr,
        lthr=lthr,
        ftp_watts=ftp_watts,
        running_threshold_pace_sec_km=threshold_pace,
        weight_kg=weight_kg,
        hr_zones=hr_zones,
        power_zones=power_zones,
        pace_zones=pace_zones,
    )


def _parse_timestamp_value(raw: Any) -> float | None:
    """Parse a waypoint ``time`` field into seconds (epoch or relative offset).

    Args:
        raw: ISO-8601 timestamp string, numeric offset in seconds, or None.

    Returns:
        Float timestamp in seconds, or None if unparseable.
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int | float):
        val = float(raw)
        return val if math.isfinite(val) else None
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
        except ValueError:
            try:
                val = float(text)
                return val if math.isfinite(val) else None
            except ValueError:
                return None
    return None


def _extract_time_series(
    waypoints: Sequence[Mapping[str, Any]],
) -> tuple[list[float], list[float]]:
    """Extract relative timestamps (seconds from start) and per-sample durations ``dt``.

    Args:
        waypoints: Sequence of stream waypoint dicts.

    Returns:
        Tuple of ``(relative_times_s, dt_seconds)`` aligned with ``waypoints``.
    """
    n = len(waypoints)
    if n == 0:
        return [], []

    parsed = [_parse_timestamp_value(wp.get("time")) for wp in waypoints]
    first_valid = next((t for t in parsed if t is not None), None)

    rel_times: list[float] = []
    if first_valid is None:
        rel_times = [float(i) for i in range(n)]
    else:
        last_t = 0.0
        for i, t in enumerate(parsed):
            if t is None:
                last_t = last_t + 1.0 if i > 0 else 0.0
            else:
                candidate = max(0.0, t - first_valid)
                last_t = candidate if candidate >= last_t else last_t
            rel_times.append(last_t)

    dts: list[float] = []
    for i in range(n):
        if i == 0:
            if n > 1:
                step = rel_times[1] - rel_times[0]
                dts.append(step if 0.0 < step <= analytics_constants.MAX_ACTIVE_GAP_SECONDS else 1.0)
            else:
                dts.append(1.0)
        else:
            step = rel_times[i] - rel_times[i - 1]
            if step <= 0.0 or step > analytics_constants.MAX_ACTIVE_GAP_SECONDS:
                dts.append(0.0)
            else:
                dts.append(step)

    return rel_times, dts


def compute_hrss_and_trimp(
    hr_waypoints: Sequence[Mapping[str, Any]],
    settings: ResolvedAthleteSettings,
) -> tuple[float | None, float | None]:
    """Compute Elevate Heart Rate Stress Score (HRSS) and Banister TRIMP.

    Normalizes HRSS such that one hour sustained at ``settings.lthr`` equals 100.

    Args:
        hr_waypoints: Heart-rate stream waypoints carrying ``hr`` (bpm) and ``time``.
        settings: Resolved athlete physiological settings.

    Returns:
        Tuple of ``(hrss, trimp)`` rounded to 2 decimals, or ``(None, None)`` when no valid HR data exist.
    """
    if not hr_waypoints or settings.max_hr <= settings.resting_hr:
        return None, None

    _, dts = _extract_time_series(hr_waypoints)
    hr_span = float(settings.max_hr - settings.resting_hr)
    trimp = 0.0
    valid_seconds = 0.0

    for wp, dt in zip(hr_waypoints, dts, strict=True):
        raw_hr = wp.get("hr")
        if raw_hr is None or isinstance(raw_hr, bool) or dt <= 0.0:
            continue
        hr = float(raw_hr)
        if not math.isfinite(hr) or hr <= 0.0:
            continue
        hrr = max(0.0, min(1.5, (hr - settings.resting_hr) / hr_span))
        dt_min = dt / 60.0
        trimp += (
            dt_min
            * hrr
            * analytics_constants.TRIMP_COEFFICIENT
            * math.exp(analytics_constants.TRIMP_EXPONENTIAL_FACTOR * hrr)
        )
        valid_seconds += dt

    if valid_seconds <= 0.0:
        return None, None

    lthr_hrr = max(0.1, min(1.0, (settings.lthr - settings.resting_hr) / hr_span))
    trimp_1h_at_lthr = (
        60.0
        * lthr_hrr
        * analytics_constants.TRIMP_COEFFICIENT
        * math.exp(analytics_constants.TRIMP_EXPONENTIAL_FACTOR * lthr_hrr)
    )
    hrss = (trimp / trimp_1h_at_lthr) * 100.0 if trimp_1h_at_lthr > 0.0 else 0.0
    return round(hrss, 2), round(trimp, 2)


def _resample_to_1hz(
    waypoints: Sequence[Mapping[str, Any]],
    value_key: str,
) -> list[float]:
    """Expand a stream into a 1-second active-time sample sequence, omitting long pauses.

    Args:
        waypoints: Stream waypoints.
        value_key: Key storing the numeric measurement.

    Returns:
        List of 1-second samples.
    """
    if not waypoints:
        return []
    _, dts = _extract_time_series(waypoints)
    samples: list[float] = []
    for wp, dt in zip(waypoints, dts, strict=True):
        raw = wp.get(value_key)
        if raw is None or isinstance(raw, bool) or dt <= 0.0:
            continue
        val = float(raw)
        if not math.isfinite(val) or val < 0.0:
            continue
        repeat = max(1, round(dt))
        samples.extend([val] * repeat)
    return samples


def _rolling_mean(values: Sequence[float], window: int) -> list[float]:
    """Compute sliding-window arithmetic means over ``values``.

    Args:
        values: Numeric sample sequence.
        window: Window length in samples.

    Returns:
        List of rolling means (falls back to overall mean when fewer than ``window`` samples exist).
    """
    n = len(values)
    if n == 0:
        return []
    if n < window:
        return [sum(values) / n]
    prefix = [0.0] * (n + 1)
    for i, v in enumerate(values):
        prefix[i + 1] = prefix[i] + v
    inv_w = 1.0 / window
    return [(prefix[i + window] - prefix[i]) * inv_w for i in range(n - window + 1)]


def compute_pss(
    power_waypoints: Sequence[Mapping[str, Any]],
    ftp_watts: int | None,
) -> tuple[float | None, float | None]:
    """Compute Power Stress Score (PSS/TSS) and Intensity Factor from power waypoints.

    Uses a 30-second rolling average raised to the 4th power to derive Normalized Power.

    Args:
        power_waypoints: Power stream waypoints carrying ``power`` (watts) and ``time``.
        ftp_watts: Athlete Functional Threshold Power in watts.

    Returns:
        Tuple of ``(pss, intensity_factor)`` or ``(None, None)`` when power or FTP is unavailable.
    """
    if not power_waypoints or ftp_watts is None or ftp_watts <= 0:
        return None, None

    samples = _resample_to_1hz(power_waypoints, "power")
    if not samples:
        return None, None

    rolling_30s = _rolling_mean(samples, 30)
    if not rolling_30s:
        return None, None

    mean_fourth = sum(p**4 for p in rolling_30s) / len(rolling_30s)
    normalized_power = mean_fourth**0.25
    intensity_factor = normalized_power / float(ftp_watts)
    duration_s = float(len(samples))
    pss = (duration_s * normalized_power * intensity_factor) / (float(ftp_watts) * 3600.0) * 100.0
    return round(pss, 2), round(intensity_factor, 4)


def _pace_value_to_speed_mps(raw_pace: float) -> float | None:
    """Convert an Endurain pace sample (s/m, or s/km if >= 10) into speed in m/s.

    Args:
        raw_pace: Raw pace value from a pace waypoint.

    Returns:
        Speed in m/s, or None when non-positive or non-finite.
    """
    if not math.isfinite(raw_pace) or raw_pace <= 0.0:
        return None
    return (1.0 / raw_pace) if raw_pace < 10.0 else (1000.0 / raw_pace)


def _pace_value_to_sec_per_km(raw_pace: float) -> float | None:
    """Convert an Endurain pace sample (s/m, or s/km if >= 10) into seconds per kilometer.

    Args:
        raw_pace: Raw pace value from a pace waypoint.

    Returns:
        Pace in seconds per kilometer, or None when non-positive or non-finite.
    """
    if not math.isfinite(raw_pace) or raw_pace <= 0.0:
        return None
    return (raw_pace * 1000.0) if raw_pace < 10.0 else raw_pace


def compute_rtss(
    pace_waypoints: Sequence[Mapping[str, Any]] | None,
    elevation_waypoints: Sequence[Mapping[str, Any]] | None,
    threshold_pace_sec_km: int | None,
    distance_m: float,
    moving_time_s: float,
) -> tuple[float | None, float | None]:
    """Compute Running Training Stress Score (rTSS) and Intensity Factor.

    Applies grade adjustment when an elevation stream is available; falls back to average
    activity speed when pace waypoints are absent.

    Args:
        pace_waypoints: Optional pace stream waypoints carrying ``pace`` (s/m) and ``time``.
        elevation_waypoints: Optional elevation stream waypoints carrying ``ele`` (m).
        threshold_pace_sec_km: Athlete running threshold pace in seconds per kilometer.
        distance_m: Total activity distance in meters.
        moving_time_s: Active moving time in seconds.

    Returns:
        Tuple of ``(rtss, intensity_factor)`` or ``(None, None)`` when inputs are insufficient.
    """
    if threshold_pace_sec_km is None or threshold_pace_sec_km <= 0:
        return None, None

    threshold_speed_mps = 1000.0 / float(threshold_pace_sec_km)

    if pace_waypoints:
        _, dts = _extract_time_series(pace_waypoints)
        ele_values: list[float | None] = []
        if elevation_waypoints and len(elevation_waypoints) == len(pace_waypoints):
            for ewp in elevation_waypoints:
                raw_e = ewp.get("ele")
                ele_values.append(float(raw_e) if raw_e is not None and not isinstance(raw_e, bool) else None)

        gap_samples: list[float] = []
        prev_ele: float | None = None
        for idx, (wp, dt) in enumerate(zip(pace_waypoints, dts, strict=True)):
            raw_pace = wp.get("pace")
            if raw_pace is None or isinstance(raw_pace, bool) or dt <= 0.0:
                continue
            speed = _pace_value_to_speed_mps(float(raw_pace))
            if speed is None or speed <= 0.2:
                continue
            gap_factor = 1.0
            if ele_values:
                cur_ele = ele_values[idx]
                if cur_ele is not None and prev_ele is not None:
                    delta_dist = speed * dt
                    if delta_dist >= 1.0:
                        grade = max(-0.3, min(0.3, (cur_ele - prev_ele) / delta_dist))
                        gap_factor = (1.0 + 3.3 * grade) if grade >= 0.0 else max(0.7, 1.0 + 1.5 * grade)
                if cur_ele is not None:
                    prev_ele = cur_ele
            repeat = max(1, round(dt))
            gap_samples.extend([speed * gap_factor] * repeat)

        if gap_samples:
            rolling = _rolling_mean(gap_samples, 30)
            ngs = (sum(v**4 for v in rolling) / len(rolling)) ** 0.25
            intensity_factor = ngs / threshold_speed_mps
            rtss = (float(len(gap_samples)) / 3600.0) * (intensity_factor**2) * 100.0
            return round(rtss, 2), round(intensity_factor, 4)

    if distance_m > 0.0 and moving_time_s > 0.0:
        avg_speed = distance_m / moving_time_s
        intensity_factor = avg_speed / threshold_speed_mps
        rtss = (moving_time_s / 3600.0) * (intensity_factor**2) * 100.0
        return round(rtss, 2), round(intensity_factor, 4)

    return None, None


def compute_zone_seconds(
    waypoints: Sequence[Mapping[str, Any]],
    value_key: str,
    zone_bounds: Sequence[tuple[float | None, float | None]],
) -> list[float]:
    """Accumulate active time in seconds spent within each configured zone range.

    A sample ``val`` falls into zone ``(low, high)`` when
    ``(low is None or val >= low) and (high is None or val < high)``.

    Args:
        waypoints: Stream waypoints containing ``value_key`` and optional ``time``.
        value_key: Measurement key inside each waypoint dictionary.
        zone_bounds: Ordered sequence of ``(low, high)`` zone threshold pairs.

    Returns:
        List of accumulated seconds matching the length of ``zone_bounds``.
    """
    totals = [0.0 for _ in zone_bounds]
    if not waypoints or not zone_bounds:
        return totals

    _, dts = _extract_time_series(waypoints)
    for wp, dt in zip(waypoints, dts, strict=True):
        raw = wp.get(value_key)
        if raw is None or isinstance(raw, bool) or dt <= 0.0:
            continue
        val = float(raw)
        if not math.isfinite(val):
            continue
        for idx, (low, high) in enumerate(zone_bounds):
            in_low = low is None or val >= low
            in_high = high is None or val < high
            if in_low and in_high:
                totals[idx] += dt
                break

    return [round(sec, 2) for sec in totals]


def compute_pace_zone_seconds(
    pace_waypoints: Sequence[Mapping[str, Any]],
    pace_zone_bounds: Sequence[tuple[float | None, float | None]],
) -> list[float]:
    """Compute time in seconds spent in each running pace zone from Endurain pace waypoints.

    Normalizes pace values from Endurain's stored ``s/m`` into ``sec/km`` before binning.

    Args:
        pace_waypoints: Pace stream waypoints carrying ``pace`` and ``time``.
        pace_zone_bounds: Ordered ``(low, high)`` bounds in seconds per kilometer.

    Returns:
        List of seconds spent in each pace zone.
    """
    normalized: list[dict[str, Any]] = []
    for wp in pace_waypoints:
        raw_pace = wp.get("pace")
        if raw_pace is None or isinstance(raw_pace, bool):
            continue
        sec_per_km = _pace_value_to_sec_per_km(float(raw_pace))
        if sec_per_km is None:
            continue
        normalized.append({"time": wp.get("time"), "pace_sec_km": sec_per_km})
    return compute_zone_seconds(normalized, "pace_sec_km", pace_zone_bounds)


def classify_form_zone(tsb: float) -> analytics_constants.FormZone:
    """Classify Training Stress Balance (TSB) into Elevate's five form zones.

    Args:
        tsb: Training Stress Balance (CTL - ATL).

    Returns:
        The Elevate form zone enum value.
    """
    if tsb < -30.0:
        return analytics_constants.FormZone.OVERLOAD
    if tsb < -10.0:
        return analytics_constants.FormZone.OPTIMAL
    if tsb <= 5.0:
        return analytics_constants.FormZone.NEUTRAL
    if tsb <= 25.0:
        return analytics_constants.FormZone.FRESH
    return analytics_constants.FormZone.TRANSITION


def compute_fitness_trend(
    daily_stress_by_date: Mapping[date, float],
    start_date: date,
    end_date: date,
) -> list[analytics_schema.FitnessTrendPoint]:
    """Compute daily CTL (42d EMA), ATL (7d EMA), TSB (CTL - ATL), and Elevate form zone.

    Warms up the exponential moving averages from the earliest date present in
    ``daily_stress_by_date`` (if earlier than ``start_date``) so the returned window
    reflects prior training load accurately.

    Args:
        daily_stress_by_date: Mapping of calendar dates to total daily stress scores.
        start_date: First date included in the output list.
        end_date: Last date included in the output list.

    Returns:
        Chronological list of :class:`FitnessTrendPoint` for ``start_date..end_date``.
    """
    if end_date < start_date:
        return []

    earliest = min(daily_stress_by_date.keys()) if daily_stress_by_date else start_date
    seed_start = min(earliest, start_date)

    ctl = 0.0
    atl = 0.0
    points: list[analytics_schema.FitnessTrendPoint] = []
    cur = seed_start
    while cur <= end_date:
        tss = float(daily_stress_by_date.get(cur, 0.0))
        ctl = ctl + (tss - ctl) / analytics_constants.CTL_TIME_CONSTANT_DAYS
        atl = atl + (tss - atl) / analytics_constants.ATL_TIME_CONSTANT_DAYS
        tsb = ctl - atl
        if cur >= start_date:
            points.append(
                analytics_schema.FitnessTrendPoint(
                    date=cur,
                    stress_score=round(tss, 2),
                    ctl=round(ctl, 2),
                    atl=round(atl, 2),
                    tsb=round(tsb, 2),
                    form_zone=classify_form_zone(tsb),
                )
            )
        cur += timedelta(days=1)

    return points


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in meters between two WGS84 coordinates.

    Args:
        lat1: First point latitude in decimal degrees.
        lon1: First point longitude in decimal degrees.
        lat2: Second point latitude in decimal degrees.
        lon2: Second point longitude in decimal degrees.

    Returns:
        Distance in meters.
    """
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    return 2.0 * analytics_constants.EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _perpendicular_distance(
    point: tuple[float, float],
    line_start: tuple[float, float],
    line_end: tuple[float, float],
) -> float:
    """Compute Euclidean perpendicular distance from ``point`` to a line segment in degree space.

    Args:
        point: Target ``(lat, lon)`` coordinate.
        line_start: Segment start ``(lat, lon)``.
        line_end: Segment end ``(lat, lon)``.

    Returns:
        Perpendicular distance in decimal degrees.
    """
    dx = line_end[0] - line_start[0]
    dy = line_end[1] - line_start[1]
    if dx == 0.0 and dy == 0.0:
        return math.hypot(point[0] - line_start[0], point[1] - line_start[1])
    t = ((point[0] - line_start[0]) * dx + (point[1] - line_start[1]) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    proj_x = line_start[0] + t * dx
    proj_y = line_start[1] + t * dy
    return math.hypot(point[0] - proj_x, point[1] - proj_y)


def simplify_gps_points(
    points: Sequence[tuple[float, float]],
    tolerance_deg: float = analytics_constants.SIMPLIFY_TOLERANCE_DEG,
) -> list[tuple[float, float]]:
    """Simplify a sequence of GPS coordinates using iterative Douglas-Peucker.

    Args:
        points: Ordered ``(lat, lon)`` coordinates.
        tolerance_deg: Simplification tolerance in decimal degrees.

    Returns:
        Simplified list of ``(lat, lon)`` coordinates preserving endpoints.
    """
    n = len(points)
    if n <= 2 or tolerance_deg <= 0.0:
        return list(points)

    keep = [False] * n
    keep[0] = True
    keep[n - 1] = True
    stack: list[tuple[int, int]] = [(0, n - 1)]

    while stack:
        start_idx, end_idx = stack.pop()
        max_dist = -1.0
        split_idx = -1
        p_start = points[start_idx]
        p_end = points[end_idx]
        for idx in range(start_idx + 1, end_idx):
            dist = _perpendicular_distance(points[idx], p_start, p_end)
            if dist > max_dist:
                max_dist = dist
                split_idx = idx
        if max_dist > tolerance_deg and split_idx != -1:
            keep[split_idx] = True
            stack.append((start_idx, split_idx))
            stack.append((split_idx, end_idx))

    return [pt for pt, flag in zip(points, keep, strict=True) if flag]


def _encode_signed_value(value: int) -> str:
    """Encode one signed delta integer using Google Encoded Polyline chunking.

    Args:
        value: Signed integer scaled by 1e5.

    Returns:
        Encoded ASCII string fragment.
    """
    shifted = ~(value << 1) if value < 0 else (value << 1)
    chunks: list[str] = []
    while shifted >= 0x20:
        chunks.append(chr((0x20 | (shifted & 0x1F)) + 63))
        shifted >>= 5
    chunks.append(chr(shifted + 63))
    return "".join(chunks)


def encode_polyline(points: Sequence[tuple[float, float]]) -> str:
    """Encode ``(lat, lon)`` coordinates using the Google Encoded Polyline Algorithm.

    Args:
        points: Ordered ``(lat, lon)`` coordinates in decimal degrees.

    Returns:
        Encoded ASCII polyline string (empty when ``points`` is empty).
    """
    if not points:
        return ""
    output: list[str] = []
    prev_lat = 0
    prev_lon = 0
    for lat, lon in points:
        lat_i = round(lat * 1e5)
        lon_i = round(lon * 1e5)
        output.append(_encode_signed_value(lat_i - prev_lat))
        output.append(_encode_signed_value(lon_i - prev_lon))
        prev_lat = lat_i
        prev_lon = lon_i
    return "".join(output)


def decode_polyline(encoded: str) -> list[tuple[float, float]]:
    """Decode a Google-encoded polyline string back into ``(lat, lon)`` coordinates.

    Args:
        encoded: Encoded ASCII polyline string.

    Returns:
        List of ``(lat, lon)`` pairs in decimal degrees.
    """
    if not encoded:
        return []
    points: list[tuple[float, float]] = []
    idx = 0
    length = len(encoded)
    lat = 0
    lon = 0

    while idx < length:
        for is_lon in (False, True):
            shift = 0
            result = 0
            while idx < length:
                byte = ord(encoded[idx]) - 63
                idx += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lon:
                lon += delta
            else:
                lat += delta
        points.append((round(lat / 1e5, 5), round(lon / 1e5, 5)))

    return points


def _average_stream_in_window(
    waypoints: Sequence[Mapping[str, Any]] | None,
    value_key: str,
    start_s: float,
    end_s: float,
) -> float | None:
    """Compute time-weighted average of a stream over ``[start_s, end_s]``.

    Args:
        waypoints: Stream waypoints.
        value_key: Numeric value key inside each waypoint.
        start_s: Window start in relative seconds.
        end_s: Window end in relative seconds.

    Returns:
        Average value over the window, or None when no valid samples fall in range.
    """
    if not waypoints or end_s <= start_s:
        return None
    rel_times, dts = _extract_time_series(waypoints)
    weighted_sum = 0.0
    weight_total = 0.0
    for wp, t, dt in zip(waypoints, rel_times, dts, strict=True):
        if t < start_s or t > end_s:
            continue
        raw = wp.get(value_key)
        if raw is None or isinstance(raw, bool):
            continue
        val = float(raw)
        if not math.isfinite(val):
            continue
        w = dt if dt > 0.0 else 1.0
        weighted_sum += val * w
        weight_total += w
    if weight_total <= 0.0:
        return None
    return round(weighted_sum / weight_total, 2)


def extract_best_efforts(
    sport_category: analytics_constants.SportCategory | str,
    map_waypoints: Sequence[Mapping[str, Any]] | None,
    speed_waypoints: Sequence[Mapping[str, Any]] | None,
    power_waypoints: Sequence[Mapping[str, Any]] | None,
    achieved_at: datetime,
) -> list[BestEffortCandidate]:
    """Extract fastest distance efforts and peak rolling power efforts for an activity.

    Args:
        sport_category: Normalized sport category (``run``, ``ride``, etc.).
        map_waypoints: Optional GPS waypoints carrying ``lat``, ``lon``, and ``time``.
        speed_waypoints: Optional speed waypoints carrying ``vel`` and ``time``.
        power_waypoints: Optional power waypoints carrying ``power`` and ``time``.
        achieved_at: UTC timestamp of the activity.

    Returns:
        List of extracted best-effort candidates.
    """
    sport = analytics_constants.SportCategory(sport_category)
    candidates: list[BestEffortCandidate] = []

    distance_targets: tuple[tuple[str, float], ...] = ()
    if sport == analytics_constants.SportCategory.RUN:
        distance_targets = analytics_constants.RUN_DISTANCE_EFFORTS
    elif sport == analytics_constants.SportCategory.RIDE:
        distance_targets = analytics_constants.RIDE_DISTANCE_EFFORTS

    if distance_targets:
        cum_times: list[float] = []
        cum_dists: list[float] = []

        if map_waypoints:
            rel_times, _ = _extract_time_series(map_waypoints)
            prev_lat: float | None = None
            prev_lon: float | None = None
            total_d = 0.0
            for wp, t in zip(map_waypoints, rel_times, strict=True):
                raw_lat = wp.get("lat")
                raw_lon = wp.get("lon")
                if raw_lat is None or raw_lon is None:
                    continue
                lat = float(raw_lat)
                lon = float(raw_lon)
                if not (math.isfinite(lat) and math.isfinite(lon)):
                    continue
                if prev_lat is not None and prev_lon is not None:
                    step_d = haversine_m(prev_lat, prev_lon, lat, lon)
                    # Ignore unrealistic GPS teleport spikes (> 500m in a single sample).
                    if step_d <= 500.0:
                        total_d += step_d
                prev_lat, prev_lon = lat, lon
                cum_times.append(t)
                cum_dists.append(total_d)
        elif speed_waypoints:
            rel_times, dts = _extract_time_series(speed_waypoints)
            total_d = 0.0
            for wp, t, dt in zip(speed_waypoints, rel_times, dts, strict=True):
                raw_vel = wp.get("vel")
                vel = float(raw_vel) if raw_vel is not None and not isinstance(raw_vel, bool) else 0.0
                if math.isfinite(vel) and vel > 0.0 and dt > 0.0:
                    total_d += vel * dt
                cum_times.append(t)
                cum_dists.append(total_d)

        if len(cum_dists) >= 2 and cum_dists[-1] > 0.0:
            n_pts = len(cum_dists)
            for effort_key, target_m in distance_targets:
                if cum_dists[-1] < target_m:
                    continue
                best_elapsed: float | None = None
                best_window: tuple[float, float] | None = None
                j = 0
                for i in range(n_pts):
                    target_end_dist = cum_dists[i] + target_m
                    while j < n_pts and cum_dists[j] < target_end_dist:
                        j += 1
                    if j >= n_pts:
                        break
                    if j > 0 and cum_dists[j] > cum_dists[j - 1]:
                        frac = (target_end_dist - cum_dists[j - 1]) / (cum_dists[j] - cum_dists[j - 1])
                        end_t = cum_times[j - 1] + frac * (cum_times[j] - cum_times[j - 1])
                    else:
                        end_t = cum_times[j]
                    elapsed = end_t - cum_times[i]
                    if elapsed > 0.0 and (best_elapsed is None or elapsed < best_elapsed):
                        best_elapsed = elapsed
                        best_window = (cum_times[i], end_t)

                if best_elapsed is not None and best_window is not None:
                    avg_power = _average_stream_in_window(power_waypoints, "power", best_window[0], best_window[1])
                    candidates.append(
                        BestEffortCandidate(
                            sport_category=sport,
                            effort_key=effort_key,
                            elapsed_seconds=round(best_elapsed, 2),
                            average_power=avg_power,
                            distance_m=target_m,
                            achieved_at=achieved_at,
                        )
                    )

    if power_waypoints:
        power_1hz = _resample_to_1hz(power_waypoints, "power")
        n_pwr = len(power_1hz)
        if n_pwr > 0:
            prefix = [0.0] * (n_pwr + 1)
            for idx, watts in enumerate(power_1hz):
                prefix[idx + 1] = prefix[idx] + watts
            for effort_key, duration_s in analytics_constants.POWER_DURATION_EFFORTS:
                if n_pwr < duration_s:
                    continue
                best_watts = max(
                    (prefix[idx + duration_s] - prefix[idx]) / duration_s for idx in range(n_pwr - duration_s + 1)
                )
                if best_watts > 0.0:
                    candidates.append(
                        BestEffortCandidate(
                            sport_category=sport,
                            effort_key=effort_key,
                            elapsed_seconds=float(duration_s),
                            average_power=round(best_watts, 1),
                            distance_m=0.0,
                            achieved_at=achieved_at,
                        )
                    )

    return candidates


def match_segment_on_track(
    segment_points: Sequence[tuple[float, float]],
    track_waypoints: Sequence[Mapping[str, Any]],
    hr_waypoints: Sequence[Mapping[str, Any]] | None = None,
    power_waypoints: Sequence[Mapping[str, Any]] | None = None,
    tolerance_m: float = analytics_constants.SEGMENT_MATCH_TOLERANCE_M,
) -> SegmentMatchResult | None:
    """Detect whether a GPS track traverses ``segment_points`` in forward order.

    Requires proximity within ``tolerance_m`` (40m default) to the segment's start, midpoint,
    and end points in monotonic forward order. If multiple laps match, returns the fastest.

    Args:
        segment_points: Decoded ``(lat, lon)`` coordinates defining the segment.
        track_waypoints: Activity map waypoints containing ``lat``, ``lon``, and ``time``.
        hr_waypoints: Optional heart-rate stream waypoints for average HR computation.
        power_waypoints: Optional power stream waypoints for average power computation.
        tolerance_m: Maximum proximity distance in meters for start/mid/end matching.

    Returns:
        The fastest matched :class:`SegmentMatchResult`, or None if no valid traversal occurred.
    """
    if len(segment_points) < 2 or len(track_waypoints) < 2:
        return None

    seg_start = segment_points[0]
    seg_mid = segment_points[len(segment_points) // 2]
    seg_end = segment_points[-1]
    seg_distance_m = sum(
        haversine_m(segment_points[i][0], segment_points[i][1], segment_points[i + 1][0], segment_points[i + 1][1])
        for i in range(len(segment_points) - 1)
    )

    rel_times, dts = _extract_time_series(track_waypoints)
    coords: list[tuple[float, float]] = []
    times: list[float] = []
    step_dts: list[float] = []
    for wp, t, dt in zip(track_waypoints, rel_times, dts, strict=True):
        raw_lat = wp.get("lat")
        raw_lon = wp.get("lon")
        if raw_lat is None or raw_lon is None:
            continue
        lat = float(raw_lat)
        lon = float(raw_lon)
        if not (math.isfinite(lat) and math.isfinite(lon)):
            continue
        coords.append((lat, lon))
        times.append(t)
        step_dts.append(dt)

    n = len(coords)
    if n < 2:
        return None

    # Precompute cumulative distances along track for plausibility validation.
    cum_dist = [0.0] * n
    for i in range(1, n):
        cum_dist[i] = cum_dist[i - 1] + haversine_m(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1])

    # Identify local-minimum start entry indices within tolerance.
    start_candidates: list[int] = []
    idx = 0
    while idx < n - 1:
        d_start = haversine_m(coords[idx][0], coords[idx][1], seg_start[0], seg_start[1])
        if d_start <= tolerance_m:
            best_i = idx
            best_d = d_start
            idx += 1
            while idx < n - 1:
                d_cur = haversine_m(coords[idx][0], coords[idx][1], seg_start[0], seg_start[1])
                if d_cur > tolerance_m:
                    break
                if d_cur < best_d:
                    best_d = d_cur
                    best_i = idx
                idx += 1
            start_candidates.append(best_i)
        else:
            idx += 1

    best_match: SegmentMatchResult | None = None
    for s_idx in start_candidates:
        mid_idx: int | None = None
        end_idx: int | None = None
        best_end_dist = tolerance_m + 1.0

        for j in range(s_idx + 1, n):
            traversed = cum_dist[j] - cum_dist[s_idx]
            if seg_distance_m > 50.0 and traversed > seg_distance_m * 2.5 + 200.0:
                break
            if mid_idx is None:
                if haversine_m(coords[j][0], coords[j][1], seg_mid[0], seg_mid[1]) <= tolerance_m:
                    mid_idx = j
                else:
                    continue
            d_end = haversine_m(coords[j][0], coords[j][1], seg_end[0], seg_end[1])
            if d_end <= tolerance_m:
                if d_end < best_end_dist:
                    best_end_dist = d_end
                    end_idx = j
            elif end_idx is not None:
                break

        if end_idx is None or end_idx <= s_idx:
            continue

        traversed = cum_dist[end_idx] - cum_dist[s_idx]
        if seg_distance_m > 50.0 and not (0.5 * seg_distance_m <= traversed <= 2.2 * seg_distance_m):
            continue

        elapsed = times[end_idx] - times[s_idx]
        if elapsed <= 0.0:
            continue

        moving = 0.0
        for k in range(s_idx + 1, end_idx + 1):
            dt_k = step_dts[k]
            if dt_k <= 0.0:
                continue
            step_d = cum_dist[k] - cum_dist[k - 1]
            if (step_d / dt_k) >= 0.3 or dt_k <= 5.0:
                moving += dt_k
        moving = min(elapsed, moving) if moving > 0.0 else elapsed

        avg_hr = _average_stream_in_window(hr_waypoints, "hr", times[s_idx], times[end_idx])
        avg_power = _average_stream_in_window(power_waypoints, "power", times[s_idx], times[end_idx])
        avg_speed = round(seg_distance_m / elapsed, 3) if seg_distance_m > 0.0 else None

        candidate = SegmentMatchResult(
            elapsed_seconds=round(elapsed, 2),
            moving_seconds=round(moving, 2),
            average_hr=avg_hr,
            average_power=avg_power,
            average_speed=avg_speed,
        )
        if best_match is None or candidate.elapsed_seconds < best_match.elapsed_seconds:
            best_match = candidate

    return best_match


def compute_eddington(
    daily_distances_km: Sequence[float],
) -> tuple[int, int, list[analytics_schema.EddingtonHistogramBin]]:
    """Compute the Eddington number E, days needed for E+1, and a progression histogram.

    The Eddington number is the largest integer ``E`` such that the athlete has completed
    at least ``E`` calendar days with distance ``>= E`` kilometers.

    Args:
        daily_distances_km: Daily cumulative distances in kilometers.

    Returns:
        Tuple of ``(eddington_number, days_needed_for_next, histogram)``.
    """
    positive = sorted((d for d in daily_distances_km if d > 0.0), reverse=True)
    eddington = 0
    for idx, dist_km in enumerate(positive, start=1):
        if dist_km >= idx:
            eddington = idx
        else:
            break

    next_target = eddington + 1
    days_at_next = sum(1 for d in positive if d >= next_target)
    days_needed_for_next = max(1, next_target - days_at_next)

    if not positive:
        histogram = [
            analytics_schema.EddingtonHistogramBin(distance_km=1, days_completed=0, days_needed=1),
        ]
        return 0, 1, histogram

    min_bin = max(1, eddington - 5)
    max_bin = max(eddington + 15, min(math.ceil(positive[0]), eddington + 25))
    histogram = []
    for km in range(min_bin, max_bin + 1):
        completed = sum(1 for d in positive if d >= km)
        histogram.append(
            analytics_schema.EddingtonHistogramBin(
                distance_km=km,
                days_completed=completed,
                days_needed=max(0, km - completed),
            )
        )

    return eddington, days_needed_for_next, histogram
