"""Service, CRUD, and subscriber integration tests backed by in-memory SQLite."""

import uuid
from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

import pytest
from jasil.events import Event
from jasil.jobs.registry import JobHandlerRegistry
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import core.exceptions as core_exceptions
import model_registry as app_model_registry
import modules.activities.activity.constants as activity_constants
import modules.activities.activity.events as activity_events
import modules.activities.activity.schema as activity_schema
import modules.activities.activity_streams.constants as stream_constants
import modules.activities.activity_streams.schema as stream_schema
import modules.analytics.constants as constants
import modules.analytics.models as analytics_models
import modules.analytics.schema as schema
import modules.analytics.service as service
import modules.analytics.subscriber_registry as subscriber_registry
import modules.analytics.subscribers as subscribers
from core.database import Base

_USER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
_OTHER_USER_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")


@pytest.fixture
def sqlite_db() -> Session:
    """Provide an isolated in-memory SQLite session with all analytics tables created."""
    app_model_registry.import_all_models()
    engine = create_engine("sqlite:///:memory:")
    analytics_tables = [
        analytics_models.AthleteSettings.__table__,
        analytics_models.ActivityAnalytics.__table__,
        analytics_models.BestEffort.__table__,
        analytics_models.PrivateSegment.__table__,
        analytics_models.SegmentEffort.__table__,
    ]
    Base.metadata.create_all(engine, tables=analytics_tables)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = factory()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _make_activity(
    *,
    activity_id: uuid.UUID | None = None,
    user_id: uuid.UUID = _USER_ID,
    activity_type: activity_constants.ActivityType = activity_constants.ActivityType.RUN,
    start_time: datetime | None = None,
    distance: int = 10000,
    total_timer_time: float = 2700.0,
    elevation_gain: int = 120,
) -> activity_schema.ActivityRead:
    return activity_schema.ActivityRead(
        id=activity_id or uuid.uuid4(),
        user_id=user_id,
        name="Morning Session",
        distance=distance,
        activity_type=activity_type,
        start_time=start_time or datetime(2026, 5, 10, 7, 30, tzinfo=UTC),
        total_timer_time=total_timer_time,
        total_elapsed_time=total_timer_time,
        elevation_gain=elevation_gain,
    )


def _make_stream(
    activity_id: uuid.UUID,
    stream_type: int,
    waypoints: list[dict[str, object]],
) -> stream_schema.ActivityStreamsRead:
    return stream_schema.ActivityStreamsRead(
        id=uuid.uuid4(),
        activity_id=activity_id,
        stream_type=stream_type,
        stream_waypoints=waypoints,
    )


class TestAthleteSettingsService:
    def test_crud_and_optimistic_concurrency(self, sqlite_db: Session) -> None:
        created = service.create_athlete_settings(
            _USER_ID,
            schema.AthleteSettingsCreate(
                effective_from=date(2026, 1, 1),
                max_hr=192,
                resting_hr=50,
                lthr=174,
                ftp_watts=260,
                running_threshold_pace_sec_km=260,
                weight_kg=71.5,
            ),
            sqlite_db,
        )
        assert created.version == 1
        assert created.ftp_watts == 260

        # Duplicate date is rejected with ConflictError
        with pytest.raises(core_exceptions.ConflictError):
            service.create_athlete_settings(
                _USER_ID,
                schema.AthleteSettingsCreate(
                    effective_from=date(2026, 1, 1),
                    max_hr=190,
                    resting_hr=55,
                ),
                sqlite_db,
            )

        page = service.list_athlete_settings(_USER_ID, sqlite_db)
        assert page.total == 1
        assert page.items[0].id == created.id

        # Stale If-Match raises PreconditionFailedError
        update_payload = schema.AthleteSettingsUpdate(
            effective_from=date(2026, 1, 1),
            max_hr=194,
            resting_hr=49,
            lthr=176,
            ftp_watts=275,
            running_threshold_pace_sec_km=255,
            weight_kg=70.5,
            hr_zones_json=None,
            power_zones_json=None,
            pace_zones_json=None,
        )
        with pytest.raises(core_exceptions.PreconditionFailedError):
            service.update_athlete_settings(created.id, _USER_ID, update_payload, sqlite_db, if_match='"99"')

        # Matching If-Match bumps version
        updated = service.update_athlete_settings(created.id, _USER_ID, update_payload, sqlite_db, if_match='"1"')
        assert updated.version == 2
        assert updated.ftp_watts == 275

        # Delete removes the record
        service.delete_athlete_settings(created.id, _USER_ID, sqlite_db)
        with pytest.raises(core_exceptions.NotFoundError):
            service.get_athlete_settings(created.id, _USER_ID, sqlite_db)


class TestComputeAndQueryAnalytics:
    def test_recompute_fitness_zones_progressions_best_efforts_heatmap_eddington_calendar_rewind(
        self,
        sqlite_db: Session,
    ) -> None:
        meters_per_deg = 111_195.0
        act_run_1 = _make_activity(
            activity_type=activity_constants.ActivityType.RUN,
            start_time=datetime(2026, 5, 1, 7, 0, tzinfo=UTC),
            distance=6000,
            total_timer_time=1500.0,
            elevation_gain=80,
        )
        act_ride_1 = _make_activity(
            activity_type=activity_constants.ActivityType.RIDE,
            start_time=datetime(2026, 5, 2, 8, 0, tzinfo=UTC),
            distance=45000,
            total_timer_time=3600.0,
            elevation_gain=650,
        )
        act_run_2 = _make_activity(
            activity_type=activity_constants.ActivityType.RUN,
            start_time=datetime(2025, 5, 1, 7, 0, tzinfo=UTC),
            distance=5000,
            total_timer_time=1400.0,
            elevation_gain=40,
        )
        activities = [act_run_1, act_ride_1, act_run_2]
        by_id = {a.id: a for a in activities}

        run_map = [{"time": i, "lat": 46.0 + (i * 4.0) / meters_per_deg, "lon": 14.5} for i in range(1501)]
        run_hr = [{"time": i, "hr": 165} for i in range(1501)]
        ride_power = [{"time": i, "power": 220} for i in range(3600)]
        ride_hr = [{"time": i, "hr": 155} for i in range(3600)]
        ride_map = [{"time": i * 10, "lat": 46.1 + (i * 100.0) / meters_per_deg, "lon": 14.6} for i in range(120)]

        def fake_list_page(user_id, db, *, page_number, num_records):
            return activities if page_number == 1 else []

        def fake_get_stream(activity_id, stream_type, db):
            if activity_id == act_run_1.id:
                if stream_type == stream_constants.STREAM_TYPE_MAP:
                    return _make_stream(activity_id, stream_type, run_map)
                if stream_type == stream_constants.STREAM_TYPE_HR:
                    return _make_stream(activity_id, stream_type, run_hr)
            if activity_id == act_ride_1.id:
                if stream_type == stream_constants.STREAM_TYPE_POWER:
                    return _make_stream(activity_id, stream_type, ride_power)
                if stream_type == stream_constants.STREAM_TYPE_HR:
                    return _make_stream(activity_id, stream_type, ride_hr)
                if stream_type == stream_constants.STREAM_TYPE_MAP:
                    return _make_stream(activity_id, stream_type, ride_map)
            return None

        with (
            patch(
                "modules.analytics.service.activity_integration.list_user_activities_page",
                side_effect=fake_list_page,
            ),
            patch(
                "modules.analytics.service.activity_integration.get_readable_activity",
                side_effect=lambda aid, uid, db: by_id[aid],
            ),
            patch(
                "modules.analytics.service.activity_streams_integration.get_stream_for_derivation",
                side_effect=fake_get_stream,
            ),
        ):
            recompute_res = service.recompute_user_analytics(_USER_ID, sqlite_db)
            assert recompute_res.activities_processed == 3

            # Activity detail read
            ride_metrics = service.get_activity_analytics(act_ride_1.id, _USER_ID, sqlite_db)
            assert ride_metrics.stress_source == constants.StressSource.POWER
            assert ride_metrics.pss is not None and ride_metrics.pss > 100.0
            assert ride_metrics.hrss is not None
            assert ride_metrics.simplified_polyline is not None

            # Fitness trend
            trend = service.get_fitness_trend(_USER_ID, sqlite_db, days=30, end_date=date(2026, 5, 10))
            assert len(trend.points) == 30
            assert trend.current_ctl > 0.0

            # Fitness trend all-data (days=0) starts at earliest activity date (2025-05-01)
            all_trend = service.get_fitness_trend(_USER_ID, sqlite_db, days=0, end_date=date(2026, 5, 10))
            assert all_trend.start_date == date(2025, 5, 1)
            assert all_trend.end_date == date(2026, 5, 10)
            assert len(all_trend.points) == (date(2026, 5, 10) - date(2025, 5, 1)).days + 1
            assert all_trend.points[0].date == date(2025, 5, 1)
            assert all_trend.current_ctl == trend.current_ctl

            # Fitness trend all-data (days=0) for brand-new user gracefully falls back to 90-day empty window
            empty_all_trend = service.get_fitness_trend(_OTHER_USER_ID, sqlite_db, days=0, end_date=date(2026, 5, 10))
            assert empty_all_trend.start_date == date(2026, 2, 10)
            assert empty_all_trend.end_date == date(2026, 5, 10)
            assert len(empty_all_trend.points) == 90
            assert empty_all_trend.current_ctl == 0.0

            # Zone distribution (HR & Power)
            hr_zones = service.get_zone_distribution(
                _USER_ID,
                sqlite_db,
                days=30,
                metric=constants.ZoneMetric.HR,
                end_date=date(2026, 5, 10),
            )
            assert hr_zones.total_seconds > 0.0
            assert len(hr_zones.zones) == 5
            assert len(hr_zones.weekly) == 1
            # 2026-05-01 (Fri) and 2026-05-02 (Sat) share ISO Monday 2026-04-27
            assert hr_zones.weekly[0].week_start == date(2026, 4, 27)
            assert set(hr_zones.weekly[0].zones.keys()) == {"z1", "z2", "z3", "z4", "z5"}
            assert abs(hr_zones.weekly[0].total_seconds - hr_zones.total_seconds) < 0.1

            pwr_zones = service.get_zone_distribution(
                _USER_ID,
                sqlite_db,
                days=30,
                metric=constants.ZoneMetric.POWER,
                sport_category=constants.SportCategoryFilter.RIDE,
                end_date=date(2026, 5, 10),
            )
            assert pwr_zones.total_seconds > 0.0
            assert len(pwr_zones.zones) == 7
            assert len(pwr_zones.weekly) == 1
            assert set(pwr_zones.weekly[0].zones.keys()) == {"z1", "z2", "z3", "z4", "z5", "z6", "z7"}

            # Year progressions
            prog = service.get_year_progressions(
                _USER_ID,
                sqlite_db,
                metric=constants.YearProgressionMetric.DISTANCE,
            )
            assert [y.year for y in prog.years] == [2025, 2026]
            assert prog.years[1].total_value == 51000.0

            # Best efforts
            best = service.get_best_efforts(_USER_ID, sqlite_db)
            keys = {(r.sport_category, r.effort_key) for r in best.records}
            assert (constants.SportCategory.RUN, "5k") in keys
            assert (constants.SportCategory.RIDE, "power_20m") in keys

            # Heatmap with bounding box
            heatmap = service.get_heatmap(
                _USER_ID,
                sqlite_db,
                min_lat=45.9,
                max_lat=46.08,
                min_lon=14.4,
                max_lon=14.55,
            )
            assert heatmap.track_count == 1
            assert heatmap.tracks[0].activity_id == act_run_1.id

            # Eddington
            edd = service.get_eddington(_USER_ID, sqlite_db, sport_category=constants.SportCategoryFilter.RIDE)
            assert edd.eddington_number == 1
            assert edd.days_needed_for_next == 1

            # Calendar
            cal = service.get_calendar(_USER_ID, sqlite_db, year=2026)
            assert cal.active_days == 2
            assert cal.longest_streak_days == 2
            assert cal.current_streak_days == 2

            # Rewind
            rewind = service.get_rewind(_USER_ID, sqlite_db, year=2026)
            assert rewind.total_activities == 2
            assert rewind.total_distance_m == 51000.0
            assert rewind.most_active_month == 5
            assert rewind.longest_distance_activity is not None
            assert rewind.longest_distance_activity.activity_id == act_ride_1.id
            assert rewind.peak_ctl > 0.0
            assert rewind.personal_records_count >= 1
            assert len(rewind.monthly) == 12
            assert [m.month for m in rewind.monthly] == list(range(1, 13))
            may = rewind.monthly[4]
            assert may.month == 5
            assert may.activity_count == 2
            assert may.distance_m == 51000.0
            assert may.moving_time_s == 5100.0
            assert may.elevation_gain_m == 730.0
            assert may.stress_score == rewind.total_stress_score
            assert rewind.monthly[0].activity_count == 0
            assert rewind.monthly[0].distance_m == 0.0

    def test_weekly_zones_multi_week_and_rewind_monthly_empty_and_populated(self, sqlite_db: Session) -> None:
        # Week 1 (ISO Monday 2026-03-02): Tue Mar 3 & Sun Mar 8
        # Week 2 (ISO Monday 2026-03-09): Wed Mar 11
        # Different month: Jan 15
        rows = [
            analytics_models.ActivityAnalytics(
                id=uuid.uuid4(),
                activity_id=uuid.uuid4(),
                user_id=_USER_ID,
                activity_date=date(2026, 1, 15),
                activity_type=activity_constants.ActivityType.RUN.value,
                sport_category=constants.SportCategory.RUN.value,
                distance_m=10000.0,
                moving_time_s=3000.0,
                elevation_gain_m=100.0,
                stress_score=60.0,
                stress_source=constants.StressSource.HR.value,
                hr_zones_seconds=[100.0, 200.0, 300.0, 0.0, 0.0],
                computed_at=datetime(2026, 1, 15, 10, 0, tzinfo=UTC),
            ),
            analytics_models.ActivityAnalytics(
                id=uuid.uuid4(),
                activity_id=uuid.uuid4(),
                user_id=_USER_ID,
                activity_date=date(2026, 3, 3),
                activity_type=activity_constants.ActivityType.RUN.value,
                sport_category=constants.SportCategory.RUN.value,
                distance_m=8000.0,
                moving_time_s=2400.0,
                elevation_gain_m=50.0,
                stress_score=50.0,
                stress_source=constants.StressSource.HR.value,
                hr_zones_seconds=[60.0, 120.0, 180.0, 40.0, 0.0],
                computed_at=datetime(2026, 3, 3, 10, 0, tzinfo=UTC),
            ),
            analytics_models.ActivityAnalytics(
                id=uuid.uuid4(),
                activity_id=uuid.uuid4(),
                user_id=_USER_ID,
                activity_date=date(2026, 3, 8),
                activity_type=activity_constants.ActivityType.RUN.value,
                sport_category=constants.SportCategory.RUN.value,
                distance_m=12000.0,
                moving_time_s=3600.0,
                elevation_gain_m=150.0,
                stress_score=80.0,
                stress_source=constants.StressSource.HR.value,
                hr_zones_seconds=[40.0, 80.0, 20.0, 60.0, 100.0],
                computed_at=datetime(2026, 3, 8, 10, 0, tzinfo=UTC),
            ),
            analytics_models.ActivityAnalytics(
                id=uuid.uuid4(),
                activity_id=uuid.uuid4(),
                user_id=_USER_ID,
                activity_date=date(2026, 3, 11),
                activity_type=activity_constants.ActivityType.RUN.value,
                sport_category=constants.SportCategory.RUN.value,
                distance_m=5000.0,
                moving_time_s=1500.0,
                elevation_gain_m=25.0,
                stress_score=35.0,
                stress_source=constants.StressSource.HR.value,
                hr_zones_seconds=[0.0, 300.0, 0.0, 0.0, 0.0],
                computed_at=datetime(2026, 3, 11, 10, 0, tzinfo=UTC),
            ),
        ]
        sqlite_db.add_all(rows)
        sqlite_db.commit()

        zones = service.get_zone_distribution(
            _USER_ID,
            sqlite_db,
            days=30,
            metric=constants.ZoneMetric.HR,
            end_date=date(2026, 3, 15),
        )
        assert [w.week_start for w in zones.weekly] == [date(2026, 3, 2), date(2026, 3, 9)]
        assert zones.weekly[0].zones == {"z1": 100.0, "z2": 200.0, "z3": 200.0, "z4": 100.0, "z5": 100.0}
        assert zones.weekly[0].total_seconds == 700.0
        assert zones.weekly[1].zones == {"z1": 0.0, "z2": 300.0, "z3": 0.0, "z4": 0.0, "z5": 0.0}
        assert zones.weekly[1].total_seconds == 300.0

        rewind_2026 = service.get_rewind(_USER_ID, sqlite_db, year=2026)
        assert len(rewind_2026.monthly) == 12
        assert rewind_2026.monthly[0].activity_count == 1
        assert rewind_2026.monthly[0].distance_m == 10000.0
        assert rewind_2026.monthly[1].activity_count == 0
        assert rewind_2026.monthly[2].activity_count == 3
        assert rewind_2026.monthly[2].distance_m == 25000.0
        assert rewind_2026.monthly[2].elevation_gain_m == 225.0
        assert rewind_2026.monthly[2].stress_score == 165.0

        # Empty year still returns 12 calendar months with zero totals
        rewind_empty = service.get_rewind(_USER_ID, sqlite_db, year=2024)
        assert len(rewind_empty.monthly) == 12
        assert all(m.activity_count == 0 and m.distance_m == 0.0 for m in rewind_empty.monthly)


class TestPrivateSegmentsService:
    def test_create_match_rematch_and_delete_segment(self, sqlite_db: Session) -> None:
        meters_per_deg = 111_195.0
        act = _make_activity(
            activity_type=activity_constants.ActivityType.RUN,
            start_time=datetime(2026, 6, 1, 7, 0, tzinfo=UTC),
            distance=1000,
            total_timer_time=200.0,
            elevation_gain=20,
        )
        map_wp = [{"time": i, "lat": 46.0 + (i * 5.0) / meters_per_deg, "lon": 14.5} for i in range(201)]
        ele_wp = [{"time": i, "ele": 300.0 + i * 0.1} for i in range(201)]
        hr_wp = [{"time": i, "hr": 162} for i in range(201)]

        def fake_stream(activity_id, stream_type, db):
            if stream_type == stream_constants.STREAM_TYPE_MAP:
                return _make_stream(activity_id, stream_type, map_wp)
            if stream_type == stream_constants.STREAM_TYPE_ELEVATION:
                return _make_stream(activity_id, stream_type, ele_wp)
            if stream_type == stream_constants.STREAM_TYPE_HR:
                return _make_stream(activity_id, stream_type, hr_wp)
            return None

        with (
            patch("modules.analytics.service.activity_integration.get_readable_activity", return_value=act),
            patch(
                "modules.analytics.service.activity_streams_integration.get_stream_for_derivation",
                side_effect=fake_stream,
            ),
        ):
            seg = service.create_segment(
                _USER_ID,
                schema.PrivateSegmentCreate(
                    activity_id=act.id,
                    name="Park Hill Sprint",
                    description="Steep climb",
                    start_index=20,
                    end_index=120,
                ),
                sqlite_db,
            )
            assert seg.name == "Park Hill Sprint"
            assert abs(seg.distance_m - 500.0) < 5.0
            assert abs(seg.elevation_gain_m - 10.0) < 0.2

            efforts = service.list_segment_efforts(seg.id, _USER_ID, sqlite_db)
            assert efforts.total == 1
            assert abs(efforts.items[0].elapsed_seconds - 100.0) < 2.0
            assert efforts.items[0].average_hr == 162.0

            rematch = service.rematch_segment(seg.id, _USER_ID, sqlite_db)
            assert rematch.efforts_matched == 1

            service.delete_segment(seg.id, _USER_ID, sqlite_db)
            with pytest.raises(core_exceptions.NotFoundError):
                service.get_segment(seg.id, _USER_ID, sqlite_db)


class TestSubscribersAndRegistry:
    def test_subscribers_handle_created_updated_deleted(self, sqlite_db: Session) -> None:
        act = _make_activity(
            activity_type=activity_constants.ActivityType.RUN,
            start_time=datetime(2026, 7, 1, 7, 0, tzinfo=UTC),
            distance=5000,
            total_timer_time=1500.0,
        )

        class _SessionCtx:
            def __enter__(self) -> Session:
                return sqlite_db

            def __exit__(self, *_args: object) -> None:
                return None

        now = datetime.now(UTC)
        with (
            patch("modules.analytics.subscribers.core_database.SessionLocal", return_value=_SessionCtx()),
            patch("modules.analytics.service.activity_integration.get_readable_activity", return_value=act),
            patch(
                "modules.analytics.service.activity_streams_integration.get_stream_for_derivation",
                return_value=None,
            ),
        ):
            created_event = Event(
                event_id=str(uuid.uuid4()),
                event_type=activity_events.ACTIVITY_CREATED,
                timestamp=now,
                payload={"schema_version": 1, "activity_id": str(act.id), "user_id": str(_USER_ID)},
                source="test",
            )
            subscribers.compute_analytics_for_created_event(created_event)
            stored = service.get_activity_analytics(act.id, _USER_ID, sqlite_db)
            assert stored.activity_id == act.id
            assert stored.distance_m == 5000.0

            updated_event = Event(
                event_id=str(uuid.uuid4()),
                event_type=activity_events.ACTIVITY_UPDATED,
                timestamp=now,
                payload={
                    "schema_version": 1,
                    "activity_id": str(act.id),
                    "user_id": str(_USER_ID),
                    "changed_fields": ["distance"],
                },
                source="test",
            )
            subscribers.compute_analytics_for_updated_event(updated_event)

            deleted_event = Event(
                event_id=str(uuid.uuid4()),
                event_type=activity_events.ACTIVITY_DELETED,
                timestamp=now,
                payload={"schema_version": 1, "activity_id": str(act.id)},
                source="test",
            )
            subscribers.cleanup_analytics_for_deleted_event(deleted_event)

            remaining = service.get_calendar(_USER_ID, sqlite_db, year=2026)
            assert remaining.active_days == 0

    def test_subscriber_registry_matches_reconciliation_net_invariant(self) -> None:
        registry = JobHandlerRegistry()
        subscriber_registry.register_durable_handlers(registry)
        declared = {net.subscriber_id for net in subscriber_registry.DURABLE_SUBSCRIBER_NETS}
        assert registry.subscriber_ids() == declared
        for net in subscriber_registry.DURABLE_SUBSCRIBER_NETS:
            assert (net.backfill is not None) != bool(net.exempt_reason)

        bus = MagicMock()
        subscriber_registry.register_bus_subscribers(bus)
        assert bus.subscribe.call_count == 3


class TestYearProgressionsAllMetrics:
    def test_compute_metrics_dict_populates_elapsed_elevation_loss_and_calories(self, sqlite_db: Session) -> None:
        from decimal import Decimal
        from types import SimpleNamespace

        act = activity_schema.ActivityRead(
            id=uuid.uuid4(),
            user_id=_USER_ID,
            name="Hilly Ride",
            distance=42000,
            activity_type=activity_constants.ActivityType.RIDE,
            start_time=datetime(2026, 6, 15, 9, 0, tzinfo=UTC),
            total_timer_time=5400.0,
            total_elapsed_time=6120.5,
            elevation_gain=850,
            elevation_loss=810,
            calories=1240,
        )
        with patch(
            "modules.analytics.service.activity_streams_integration.get_stream_for_derivation",
            return_value=None,
        ):
            metrics_dict, _, _, _, _ = service._compute_metrics_dict(act, _USER_ID, [], sqlite_db)

        assert metrics_dict["distance_m"] == 42000.0
        assert metrics_dict["moving_time_s"] == 5400.0
        assert metrics_dict["elapsed_time_s"] == 6120.5
        assert metrics_dict["elevation_gain_m"] == 850.0
        assert metrics_dict["elevation_loss_m"] == 810.0
        assert metrics_dict["calories"] == 1240.0

        # Handles None, Decimal, and negative values safely
        decimal_act = SimpleNamespace(
            id=uuid.uuid4(),
            user_id=_USER_ID,
            activity_type=activity_constants.ActivityType.RUN,
            start_time=datetime(2026, 6, 16, 7, 0, tzinfo=UTC),
            distance=Decimal("5000.5"),
            total_timer_time=Decimal("1500.25"),
            total_elapsed_time=None,
            elevation_gain=None,
            elevation_loss=Decimal("-15.0"),
            calories=Decimal("320.5"),
        )
        with patch(
            "modules.analytics.service.activity_streams_integration.get_stream_for_derivation",
            return_value=None,
        ):
            dec_metrics, _, _, _, _ = service._compute_metrics_dict(
                decimal_act,  # type: ignore[arg-type]
                _USER_ID,
                [],
                sqlite_db,
            )

        assert dec_metrics["distance_m"] == 5000.5
        assert dec_metrics["moving_time_s"] == 1500.25
        assert dec_metrics["elapsed_time_s"] == 0.0
        assert dec_metrics["elevation_gain_m"] == 0.0
        assert dec_metrics["elevation_loss_m"] == 0.0
        assert dec_metrics["calories"] == 320.5

    def test_get_year_progressions_supports_all_eight_metrics(self, sqlite_db: Session) -> None:
        rows = [
            analytics_models.ActivityAnalytics(
                id=uuid.uuid4(),
                activity_id=uuid.uuid4(),
                user_id=_USER_ID,
                activity_date=date(2026, 3, 1),
                activity_type=activity_constants.ActivityType.RIDE.value,
                sport_category=constants.SportCategory.RIDE.value,
                distance_m=30000.0,
                moving_time_s=3600.0,
                elapsed_time_s=4200.0,
                elevation_gain_m=500.0,
                elevation_loss_m=480.0,
                calories=900.0,
                stress_score=75.0,
                stress_source=constants.StressSource.DURATION.value,
                computed_at=datetime(2026, 3, 1, 10, 0, tzinfo=UTC),
            ),
            analytics_models.ActivityAnalytics(
                id=uuid.uuid4(),
                activity_id=uuid.uuid4(),
                user_id=_USER_ID,
                activity_date=date(2026, 3, 10),
                activity_type=activity_constants.ActivityType.RUN.value,
                sport_category=constants.SportCategory.RUN.value,
                distance_m=10000.0,
                moving_time_s=2700.0,
                elapsed_time_s=3000.0,
                elevation_gain_m=120.0,
                elevation_loss_m=115.0,
                calories=650.0,
                stress_score=55.0,
                stress_source=constants.StressSource.DURATION.value,
                computed_at=datetime(2026, 3, 10, 10, 0, tzinfo=UTC),
            ),
        ]
        sqlite_db.add_all(rows)
        sqlite_db.commit()

        expected_totals = {
            constants.YearProgressionMetric.DISTANCE: 40000.0,
            constants.YearProgressionMetric.TIME: 6300.0,
            constants.YearProgressionMetric.ELAPSED_TIME: 7200.0,
            constants.YearProgressionMetric.ELEVATION: 620.0,
            constants.YearProgressionMetric.ELEVATION_LOSS: 595.0,
            constants.YearProgressionMetric.COUNT: 2.0,
            constants.YearProgressionMetric.STRESS: 130.0,
            constants.YearProgressionMetric.CALORIES: 1550.0,
        }
        assert set(expected_totals.keys()) == set(constants.YearProgressionMetric)

        for metric, expected_total in expected_totals.items():
            resp = service.get_year_progressions(_USER_ID, sqlite_db, metric=metric)
            assert resp.metric == metric
            assert len(resp.years) == 1
            assert resp.years[0].year == 2026
            assert resp.years[0].total_value == expected_total
            assert len(resp.years[0].points) == 2
            assert resp.years[0].points[-1].cumulative_value == expected_total
