"""Unit tests for the pure analytics computation engine."""

import math
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest

import modules.activities.activity.constants as activity_constants
import modules.analytics.computation as computation
import modules.analytics.constants as constants
import modules.analytics.schema as schema


class TestSportCategoryMapping:
    @pytest.mark.parametrize(
        ("activity_type", "expected"),
        [
            (activity_constants.ActivityType.RUN.stored, constants.SportCategory.RUN),
            (activity_constants.ActivityType.TRAIL_RUN.stored, constants.SportCategory.RUN),
            (activity_constants.ActivityType.TRACK_RUN.stored, constants.SportCategory.RUN),
            (activity_constants.ActivityType.TREADMILL_RUN.stored, constants.SportCategory.RUN),
            (activity_constants.ActivityType.RIDE.stored, constants.SportCategory.RIDE),
            (activity_constants.ActivityType.GRAVEL_RIDE.stored, constants.SportCategory.RIDE),
            (activity_constants.ActivityType.MTB_RIDE.stored, constants.SportCategory.RIDE),
            (activity_constants.ActivityType.VIRTUAL_RIDE.stored, constants.SportCategory.RIDE),
            (activity_constants.ActivityType.EBIKE_RIDE.stored, constants.SportCategory.RIDE),
            (activity_constants.ActivityType.LAP_SWIMMING.stored, constants.SportCategory.SWIM),
            (activity_constants.ActivityType.OPEN_WATER_SWIMMING.stored, constants.SportCategory.SWIM),
            (activity_constants.ActivityType.WALK.stored, constants.SportCategory.WALK),
            (activity_constants.ActivityType.HIKE.stored, constants.SportCategory.WALK),
            (activity_constants.ActivityType.INDOOR_WALK.stored, constants.SportCategory.WALK),
            (activity_constants.ActivityType.YOGA.stored, constants.SportCategory.OTHER),
            (activity_constants.ActivityType.STRENGTH_TRAINING.stored, constants.SportCategory.OTHER),
            (9999, constants.SportCategory.OTHER),
        ],
    )
    def test_maps_activity_types(self, activity_type: int, expected: constants.SportCategory) -> None:
        assert computation.map_activity_type_to_sport_category(activity_type) == expected


class TestResolveAthleteSettings:
    def test_defaults_when_empty(self) -> None:
        resolved = computation.resolve_athlete_settings([], date(2026, 5, 1))
        assert resolved.max_hr == 190
        assert resolved.resting_hr == 60
        assert resolved.lthr == 170
        assert resolved.ftp_watts == 200
        assert resolved.running_threshold_pace_sec_km == 300
        assert len(resolved.hr_zones) == 5
        assert len(resolved.power_zones) == 7
        assert len(resolved.pace_zones) == 5

    def test_selects_most_recent_effective_date(self) -> None:
        uid = uuid.uuid4()
        early = schema.AthleteSettingsRead(
            id=uuid.uuid4(),
            user_id=uid,
            effective_from=date(2025, 1, 1),
            max_hr=195,
            resting_hr=50,
            lthr=175,
            ftp_watts=240,
            running_threshold_pace_sec_km=270,
            version=1,
        )
        later = schema.AthleteSettingsRead(
            id=uuid.uuid4(),
            user_id=uid,
            effective_from=date(2026, 3, 1),
            max_hr=192,
            resting_hr=48,
            lthr=172,
            ftp_watts=275,
            running_threshold_pace_sec_km=255,
            version=1,
        )
        future = schema.AthleteSettingsRead(
            id=uuid.uuid4(),
            user_id=uid,
            effective_from=date(2026, 9, 1),
            max_hr=190,
            resting_hr=46,
            lthr=170,
            ftp_watts=300,
            running_threshold_pace_sec_km=240,
            version=1,
        )

        # Before any configured record -> defaults
        before = computation.resolve_athlete_settings([early, later, future], date(2024, 12, 31))
        assert before.ftp_watts == 200

        # Between early and later -> early
        mid = computation.resolve_athlete_settings([early, later, future], date(2025, 6, 15))
        assert mid.ftp_watts == 240
        assert mid.lthr == 175

        # On or after later, before future -> later
        current = computation.resolve_athlete_settings([early, later, future], date(2026, 4, 10))
        assert current.ftp_watts == 275
        assert current.running_threshold_pace_sec_km == 255


class TestStressScores:
    def test_hrss_one_hour_at_lthr_equals_100(self) -> None:
        settings = computation.resolve_athlete_settings([], date(2026, 1, 1))
        waypoints = [{"time": i, "hr": settings.lthr} for i in range(3600)]
        hrss, trimp = computation.compute_hrss_and_trimp(waypoints, settings)
        assert hrss is not None
        assert trimp is not None
        assert abs(hrss - 100.0) < 0.5
        assert trimp > 0.0

    def test_hrss_handles_iso_timestamps_and_empty(self) -> None:
        settings = computation.resolve_athlete_settings([], date(2026, 1, 1))
        assert computation.compute_hrss_and_trimp([], settings) == (None, None)

        start = datetime(2026, 1, 1, 8, 0, 0, tzinfo=UTC)
        waypoints = [{"time": (start + timedelta(seconds=i)).isoformat(), "hr": 150} for i in range(1800)]
        hrss, trimp = computation.compute_hrss_and_trimp(waypoints, settings)
        assert hrss is not None and 0.0 < hrss < 60.0
        assert trimp is not None and trimp > 0.0

    def test_pss_one_hour_at_ftp_equals_100(self) -> None:
        waypoints = [{"time": i, "power": 250} for i in range(3600)]
        pss, intensity_factor = computation.compute_pss(waypoints, 250)
        assert pss is not None
        assert intensity_factor is not None
        assert abs(pss - 100.0) < 0.5
        assert abs(intensity_factor - 1.0) < 0.01

    def test_pss_variable_effort_higher_than_steady_average(self) -> None:
        # Alternating 30s at 300W and 30s at 100W -> avg 200W, but NP > 200W
        waypoints = [{"time": i, "power": 300 if (i // 60) % 2 == 0 else 100} for i in range(1200)]
        pss, intensity_factor = computation.compute_pss(waypoints, 200)
        assert pss is not None and intensity_factor is not None
        assert intensity_factor > 1.0

    def test_rtss_one_hour_flat_at_threshold_equals_100(self) -> None:
        # 300 sec/km == 0.3 s/m
        waypoints = [{"time": i, "pace": 0.3} for i in range(3600)]
        rtss, intensity_factor = computation.compute_rtss(waypoints, None, 300, 12000.0, 3600.0)
        assert rtss is not None and intensity_factor is not None
        assert abs(rtss - 100.0) < 0.5
        assert abs(intensity_factor - 1.0) < 0.01

    def test_rtss_uphill_grade_increases_stress(self) -> None:
        pace_wp = [{"time": i, "pace": 0.3} for i in range(600)]
        flat_ele = [{"time": i, "ele": 100.0} for i in range(600)]
        climb_ele = [{"time": i, "ele": 100.0 + i * 0.2} for i in range(600)]
        flat_rtss, _ = computation.compute_rtss(pace_wp, flat_ele, 300, 2000.0, 600.0)
        climb_rtss, _ = computation.compute_rtss(pace_wp, climb_ele, 300, 2000.0, 600.0)
        assert flat_rtss is not None and climb_rtss is not None
        assert climb_rtss > flat_rtss

    def test_rtss_fallback_without_pace_stream(self) -> None:
        rtss, intensity_factor = computation.compute_rtss(None, None, 300, 12000.0, 3600.0)
        assert rtss == 100.0
        assert intensity_factor == 1.0


class TestZonesAndFitnessTrend:
    def test_compute_zone_seconds(self) -> None:
        bounds = computation.default_hr_zone_bounds(170)
        waypoints = [
            {"time": 0, "hr": 120},  # Z1
            {"time": 10, "hr": 145},  # Z2
            {"time": 20, "hr": 155},  # Z3
            {"time": 30, "hr": 165},  # Z4
            {"time": 40, "hr": 175},  # Z5
        ]
        zones = computation.compute_zone_seconds(waypoints, "hr", bounds)
        assert len(zones) == 5
        assert zones == [10.0, 10.0, 10.0, 10.0, 10.0]

    def test_compute_pace_zone_seconds(self) -> None:
        bounds = computation.default_pace_zone_bounds(300)
        # 0.42 s/m = 420 s/km (Z1 easy), 0.30 s/m = 300 s/km (Z4 threshold), 0.25 s/m = 250 s/km (Z5 interval)
        waypoints = [
            {"time": 0, "pace": 0.42},
            {"time": 10, "pace": 0.30},
            {"time": 20, "pace": 0.25},
        ]
        zones = computation.compute_pace_zone_seconds(waypoints, bounds)
        assert len(zones) == 5
        assert zones[0] == 10.0
        assert zones[3] == 10.0
        assert zones[4] == 10.0

    def test_compute_fitness_trend_ema_and_form_zones(self) -> None:
        start = date(2026, 1, 1)
        # Heavy 10-day training block followed by rest
        daily = {start + timedelta(days=i): 150.0 for i in range(10)}
        points = computation.compute_fitness_trend(daily, start, start + timedelta(days=30))
        assert len(points) == 31
        # After 10 consecutive 150-TSS days, ATL >> CTL so TSB << -30 (overload)
        assert points[9].atl > points[9].ctl
        assert points[9].tsb == round(points[9].ctl - points[9].atl, 2)
        assert points[9].form_zone == constants.FormZone.OVERLOAD
        # After 20 rest days, ATL drops faster than CTL so TSB becomes positive
        assert points[-1].tsb > 0.0
        assert points[-1].form_zone in {constants.FormZone.FRESH, constants.FormZone.TRANSITION}

    @pytest.mark.parametrize(
        ("tsb", "expected"),
        [
            (-35.0, constants.FormZone.OVERLOAD),
            (-20.0, constants.FormZone.OPTIMAL),
            (-5.0, constants.FormZone.NEUTRAL),
            (15.0, constants.FormZone.FRESH),
            (30.0, constants.FormZone.TRANSITION),
        ],
    )
    def test_classify_form_zone_boundaries(self, tsb: float, expected: constants.FormZone) -> None:
        assert computation.classify_form_zone(tsb) == expected


class TestBestEfforts:
    def test_extracts_run_distance_and_power_efforts(self) -> None:
        # Move due north at ~4.0 m/s for 1500s -> ~6000m (covers 400m, 1k, 5k)
        meters_per_deg_lat = 111_195.0
        map_wp = [{"time": i, "lat": 45.0 + (i * 4.0) / meters_per_deg_lat, "lon": 14.0} for i in range(1501)]
        power_wp = [{"time": i, "power": 320.0 if 200 <= i < 260 else 220.0} for i in range(1501)]
        achieved = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)
        efforts = computation.extract_best_efforts(
            constants.SportCategory.RUN,
            map_wp,
            None,
            power_wp,
            achieved,
        )
        by_key = {e.effort_key: e for e in efforts}
        assert {"400m", "1k", "5k", "power_1m", "power_5m", "power_20m"} <= set(by_key.keys())
        assert "10k" not in by_key
        assert abs(by_key["1k"].elapsed_seconds - 250.0) < 3.0
        assert abs(by_key["5k"].elapsed_seconds - 1250.0) < 10.0
        assert by_key["power_1m"].average_power == 320.0


class TestGeospatialAndSegments:
    def test_polyline_reference_round_trip(self) -> None:
        points = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
        encoded = computation.encode_polyline(points)
        assert encoded == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
        decoded = computation.decode_polyline(encoded)
        assert decoded == points

    def test_simplify_gps_points_preserves_shape(self) -> None:
        # Straight line with collinear intermediate points + sharp corner
        pts = [(0.0, 0.0), (0.0, 0.001), (0.0, 0.002), (0.0, 0.003), (0.005, 0.003)]
        simplified = computation.simplify_gps_points(pts, tolerance_deg=0.0001)
        assert simplified == [(0.0, 0.0), (0.0, 0.003), (0.005, 0.003)]

    def test_match_segment_forward_only_and_rejects_reverse(self) -> None:
        meters_per_deg = 111_195.0
        seg_pts = [(46.0 + (i * 50.0) / meters_per_deg, 14.5) for i in range(11)]  # 500m segment
        # Forward track: 100m lead-in + 500m segment + 100m lead-out at 5 m/s (100s on segment)
        forward_track = [
            {"time": i, "lat": 46.0 + (-100.0 + i * 5.0) / meters_per_deg, "lon": 14.5} for i in range(141)
        ]
        hr_wp = [{"time": i, "hr": 165} for i in range(141)]
        pwr_wp = [{"time": i, "power": 280} for i in range(141)]

        match = computation.match_segment_on_track(seg_pts, forward_track, hr_wp, pwr_wp)
        assert match is not None
        assert math.isclose(match.elapsed_seconds, 100.0, abs_tol=2.0)
        assert match.average_hr == 165.0
        assert match.average_power == 280.0
        assert match.average_speed is not None and abs(match.average_speed - 5.0) < 0.2

        # Reverse track must not match
        reverse_track = [{"time": i, "lat": 46.0 + (600.0 - i * 5.0) / meters_per_deg, "lon": 14.5} for i in range(141)]
        assert computation.match_segment_on_track(seg_pts, reverse_track) is None

        # Parallel track shifted 100m east (> 40m tolerance) must not match
        shifted_track = [
            {"time": i, "lat": 46.0 + (-100.0 + i * 5.0) / meters_per_deg, "lon": 14.502} for i in range(141)
        ]
        assert computation.match_segment_on_track(seg_pts, shifted_track) is None


class TestEddington:
    def test_empty(self) -> None:
        e, needed, hist = computation.compute_eddington([])
        assert e == 0
        assert needed == 1
        assert len(hist) == 1

    def test_known_sequence(self) -> None:
        # 5 days >= 5km, only 3 days >= 6km -> E = 5, need 6 - 3 = 3 more days of >= 6km
        distances = [12.0, 8.5, 6.2, 5.5, 5.0, 4.9, 3.0]
        e, needed, hist = computation.compute_eddington(distances)
        assert e == 5
        assert needed == 3
        bin_6 = next(b for b in hist if b.distance_km == 6)
        assert bin_6.days_completed == 3
        assert bin_6.days_needed == 3
