"""HTTP router tests for the analytics module."""

import uuid
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import core.database as core_db
import core.exceptions as core_exceptions
import model_registry as app_model_registry
import modules.activities.activity.constants as activity_constants
import modules.activities.activity.schema as activity_schema
import modules.activities.activity_streams.constants as stream_constants
import modules.activities.activity_streams.schema as stream_schema
import modules.analytics.models as analytics_models
import modules.analytics.router as analytics_router
import modules.auth.dependencies as auth_dependencies
from core.database import Base

_USER_ID = uuid.UUID("33333333-3333-4333-8333-333333333333")


@pytest.fixture
def client() -> TestClient:
    """Create a TestClient wired to an in-memory SQLite DB with analytics tables."""
    app_model_registry.import_all_models()
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    analytics_tables = [
        analytics_models.AthleteSettings.__table__,
        analytics_models.ActivityAnalytics.__table__,
        analytics_models.BestEffort.__table__,
        analytics_models.PrivateSegment.__table__,
        analytics_models.SegmentEffort.__table__,
    ]
    Base.metadata.create_all(engine, tables=analytics_tables)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db: Session = factory()

    app = FastAPI()
    app.include_router(analytics_router.router, prefix="/api/v1/analytics")
    core_exceptions.register_exception_handlers(app)

    app.dependency_overrides[auth_dependencies.check_scopes] = lambda: None
    app.dependency_overrides[auth_dependencies.get_current_user_id] = lambda: _USER_ID
    app.dependency_overrides[core_db.get_db] = lambda: db

    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        db.close()
        engine.dispose()


class TestAthleteSettingsRoutes:
    def test_full_lifecycle_and_etag_preconditions(self, client: TestClient) -> None:
        create_resp = client.post(
            "/api/v1/analytics/athlete-settings",
            json={
                "effective_from": "2026-01-01",
                "max_hr": 190,
                "resting_hr": 52,
                "lthr": 172,
                "ftp_watts": 250,
                "running_threshold_pace_sec_km": 270,
                "weight_kg": 72.0,
            },
        )
        assert create_resp.status_code == 201
        assert create_resp.headers["ETag"] == '"1"'
        assert create_resp.headers["Location"].startswith("/api/v1/analytics/athlete-settings/")
        settings_id = create_resp.json()["id"]

        # GET by id returns ETag
        get_resp = client.get(f"/api/v1/analytics/athlete-settings/{settings_id}")
        assert get_resp.status_code == 200
        assert get_resp.headers["ETag"] == '"1"'

        # LIST returns Page envelope
        list_resp = client.get("/api/v1/analytics/athlete-settings")
        assert list_resp.status_code == 200
        assert list_resp.json()["total"] == 1
        assert len(list_resp.json()["items"]) == 1

        update_body = {
            "effective_from": "2026-01-01",
            "max_hr": 192,
            "resting_hr": 50,
            "lthr": 174,
            "ftp_watts": 265,
            "running_threshold_pace_sec_km": 260,
            "weight_kg": 71.0,
            "hr_zones_json": None,
            "power_zones_json": None,
            "pace_zones_json": None,
        }

        # PUT without If-Match -> 428
        missing_if_match = client.put(f"/api/v1/analytics/athlete-settings/{settings_id}", json=update_body)
        assert missing_if_match.status_code == 428

        # PUT with wildcard If-Match -> 400
        wildcard_if_match = client.put(
            f"/api/v1/analytics/athlete-settings/{settings_id}",
            json=update_body,
            headers={"If-Match": "*"},
        )
        assert wildcard_if_match.status_code == 400

        # PUT with stale If-Match -> 412
        stale_if_match = client.put(
            f"/api/v1/analytics/athlete-settings/{settings_id}",
            json=update_body,
            headers={"If-Match": '"99"'},
        )
        assert stale_if_match.status_code == 412

        # PUT with current If-Match -> 200 + bumped ETag
        ok_put = client.put(
            f"/api/v1/analytics/athlete-settings/{settings_id}",
            json=update_body,
            headers={"If-Match": '"1"'},
        )
        assert ok_put.status_code == 200
        assert ok_put.headers["ETag"] == '"2"'
        assert ok_put.json()["ftp_watts"] == 265

        # DELETE -> 204
        del_resp = client.delete(f"/api/v1/analytics/athlete-settings/{settings_id}")
        assert del_resp.status_code == 204
        assert client.get(f"/api/v1/analytics/athlete-settings/{settings_id}").status_code == 404


class TestAnalyticsEndpoints:
    def test_recompute_and_read_endpoints_and_segments(self, client: TestClient) -> None:
        meters_per_deg = 111_195.0
        act_id = uuid.uuid4()
        act = activity_schema.ActivityRead(
            id=act_id,
            user_id=_USER_ID,
            name="Threshold Ride",
            distance=30000,
            activity_type=activity_constants.ActivityType.RIDE,
            start_time=datetime(2026, 4, 15, 8, 0, tzinfo=UTC),
            total_timer_time=3600.0,
            total_elapsed_time=3600.0,
            elevation_gain=420,
        )
        map_wp = [{"time": i * 5, "lat": 46.0 + (i * 25.0) / meters_per_deg, "lon": 14.5} for i in range(100)]
        hr_wp = [{"time": i, "hr": 160} for i in range(1800)]
        pwr_wp = [{"time": i, "power": 240} for i in range(1800)]

        def fake_list_page(user_id, db, *, page_number, num_records):
            return [act] if page_number == 1 else []

        def fake_stream(activity_id, stream_type, db):
            if stream_type == stream_constants.STREAM_TYPE_MAP:
                return stream_schema.ActivityStreamsRead(
                    id=uuid.uuid4(),
                    activity_id=activity_id,
                    stream_type=stream_type,
                    stream_waypoints=map_wp,
                )
            if stream_type == stream_constants.STREAM_TYPE_HR:
                return stream_schema.ActivityStreamsRead(
                    id=uuid.uuid4(),
                    activity_id=activity_id,
                    stream_type=stream_type,
                    stream_waypoints=hr_wp,
                )
            if stream_type == stream_constants.STREAM_TYPE_POWER:
                return stream_schema.ActivityStreamsRead(
                    id=uuid.uuid4(),
                    activity_id=activity_id,
                    stream_type=stream_type,
                    stream_waypoints=pwr_wp,
                )
            return None

        with (
            patch(
                "modules.analytics.service.activity_integration.list_user_activities_page",
                side_effect=fake_list_page,
            ),
            patch(
                "modules.analytics.service.activity_integration.get_readable_activity",
                return_value=act,
            ),
            patch(
                "modules.analytics.service.activity_streams_integration.get_stream_for_derivation",
                side_effect=fake_stream,
            ),
        ):
            recompute = client.post("/api/v1/analytics/recompute")
            assert recompute.status_code == 200
            assert recompute.json()["activities_processed"] == 1

            detail = client.get(f"/api/v1/analytics/activities/{act_id}")
            assert detail.status_code == 200
            assert detail.json()["activity_type"] == "ride"
            assert detail.json()["stress_source"] == "power"

            trend = client.get("/api/v1/analytics/fitness-trend?days=180&sport_category=all")
            assert trend.status_code == 200
            assert len(trend.json()["points"]) == 180

            trend_all = client.get("/api/v1/analytics/fitness-trend?days=0&sport_category=all")
            assert trend_all.status_code == 200
            trend_all_body = trend_all.json()
            assert trend_all_body["start_date"] == "2026-04-15"
            assert trend_all_body["points"][0]["date"] == "2026-04-15"
            assert len(trend_all_body["points"]) >= 1

            zones = client.get("/api/v1/analytics/zones?days=365&metric=power&sport_category=ride")
            assert zones.status_code == 200
            zones_body = zones.json()
            assert len(zones_body["zones"]) == 7
            assert len(zones_body["weekly"]) == 1
            assert zones_body["weekly"][0]["week_start"] == "2026-04-13"
            assert zones_body["weekly"][0]["total_seconds"] > 0.0
            assert set(zones_body["weekly"][0]["zones"].keys()) == {"z1", "z2", "z3", "z4", "z5", "z6", "z7"}

            for metric_name, expected_val in (
                ("distance", 30000.0),
                ("time", 3600.0),
                ("elapsed_time", 3600.0),
                ("elevation", 420.0),
                ("elevation_loss", 0.0),
                ("count", 1.0),
                ("calories", 0.0),
            ):
                prog = client.get(f"/api/v1/analytics/year-progressions?metric={metric_name}&sport_category=all")
                assert prog.status_code == 200
                assert prog.json()["metric"] == metric_name
                assert prog.json()["years"][0]["year"] == 2026
                assert prog.json()["years"][0]["total_value"] == expected_val

            stress_prog = client.get("/api/v1/analytics/year-progressions?metric=stress&sport_category=all")
            assert stress_prog.status_code == 200
            assert stress_prog.json()["metric"] == "stress"
            assert stress_prog.json()["years"][0]["total_value"] > 0.0

            efforts = client.get("/api/v1/analytics/best-efforts?sport_category=ride")
            assert efforts.status_code == 200
            assert len(efforts.json()["records"]) >= 1

            heatmap = client.get(
                "/api/v1/analytics/heatmap?sport_category=ride&start_date=2026-01-01&end_date=2026-12-31"
            )
            assert heatmap.status_code == 200
            assert heatmap.json()["track_count"] == 1

            edd = client.get("/api/v1/analytics/eddington?sport_category=ride")
            assert edd.status_code == 200
            assert edd.json()["eddington_number"] == 1

            cal = client.get("/api/v1/analytics/calendar?year=2026&sport_category=all")
            assert cal.status_code == 200
            assert cal.json()["active_days"] == 1

            rewind = client.get("/api/v1/analytics/rewind?year=2026")
            assert rewind.status_code == 200
            rewind_body = rewind.json()
            assert rewind_body["total_activities"] == 1
            assert len(rewind_body["monthly"]) == 12
            assert [m["month"] for m in rewind_body["monthly"]] == list(range(1, 13))
            assert rewind_body["monthly"][3]["activity_count"] == 1
            assert rewind_body["monthly"][3]["distance_m"] == 30000.0
            assert rewind_body["monthly"][0]["activity_count"] == 0

            # Create segment -> 201 + Location + ETag
            seg_create = client.post(
                "/api/v1/analytics/segments",
                json={
                    "activity_id": str(act_id),
                    "name": "River Flat",
                    "description": "Fast straightaway",
                    "start_index": 10,
                    "end_index": 40,
                },
            )
            assert seg_create.status_code == 201
            assert seg_create.headers["ETag"] == '"1"'
            seg_id = seg_create.json()["id"]
            assert seg_create.headers["Location"] == f"/api/v1/analytics/segments/{seg_id}"

            seg_list = client.get("/api/v1/analytics/segments")
            assert seg_list.status_code == 200
            assert seg_list.json()["total"] == 1

            seg_get = client.get(f"/api/v1/analytics/segments/{seg_id}")
            assert seg_get.status_code == 200
            assert seg_get.headers["ETag"] == '"1"'

            seg_efforts = client.get(f"/api/v1/analytics/segments/{seg_id}/efforts")
            assert seg_efforts.status_code == 200
            assert seg_efforts.json()["total"] == 1

            seg_rematch = client.post(f"/api/v1/analytics/segments/{seg_id}/rematch")
            assert seg_rematch.status_code == 200
            assert seg_rematch.json()["efforts_matched"] == 1

            seg_delete = client.delete(f"/api/v1/analytics/segments/{seg_id}")
            assert seg_delete.status_code == 204
            assert client.get(f"/api/v1/analytics/segments/{seg_id}").status_code == 404

    def test_fitness_trend_days_zero_empty_account_and_bounds(self, client: TestClient) -> None:
        empty_all = client.get("/api/v1/analytics/fitness-trend?days=0")
        assert empty_all.status_code == 200
        body = empty_all.json()
        assert len(body["points"]) == 90
        assert body["current_ctl"] == 0.0

        assert client.get("/api/v1/analytics/fitness-trend?days=-1").status_code == 422
        assert client.get("/api/v1/analytics/fitness-trend?days=3651").status_code == 422
        assert client.get("/api/v1/analytics/fitness-trend?days=3650").status_code == 200
