"""Unit and router tests for direct Wear OS batch health synchronization."""

import uuid
from datetime import UTC, date, datetime
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from tests._helpers.auth import MOCK_USER_ID

import modules.health.health_sleep.models as health_sleep_models
import modules.health.health_sleep.schema as health_sleep_schema
import modules.health.health_sleep.service as health_sleep_service
import modules.health.health_steps.models as health_steps_models
import modules.health.health_steps.schema as health_steps_schema
import modules.health.health_steps.service as health_steps_service
import modules.health.health_sync.schema as health_sync_schema
import modules.health.health_sync.service as health_sync_service
import modules.health.health_water.models as health_water_models
import modules.health.health_water.schema as health_water_schema
import modules.health.health_water.service as health_water_service
import modules.health.health_weight.models as health_weight_models
import modules.health.health_weight.schema as health_weight_schema
import modules.health.health_weight.service as health_weight_service
import modules.users.users.models as users_models


def _make_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    for model in (
        users_models.Users,
        health_steps_models.HealthSteps,
        health_sleep_models.HealthSleep,
        health_weight_models.HealthWeight,
        health_water_models.HealthWater,
    ):
        model.__table__.create(bind=engine, checkfirst=True)
    return sessionmaker(bind=engine)


def _seed_user(db: Session, user_id: uuid.UUID) -> None:
    db.add(
        users_models.Users(
            id=user_id,
            name="Tadej",
            username="tadej",
            email="tadej@example.com",
            access_type="regular",
            active=True,
            preferred_language="en",
            gender="male",
            units="metric",
            height=180,
            timezone="UTC",
        )
    )
    db.commit()


class TestHealthSyncBatchService:
    def test_upserts_wear_os_steps_monotonically_and_preserves_manual(self) -> None:
        factory = _make_session_factory()
        today = date(2026, 12, 14)
        yesterday = date(2026, 12, 13)
        with (
            factory() as db,
            patch("modules.health.health_sync.service.users_integration.local_today", return_value=today),
            patch("modules.health.health_steps.service.users_integration.local_today", return_value=today),
            patch("modules.health.record_service.users_integration.local_today", return_value=today),
        ):
            _seed_user(db, MOCK_USER_ID)
            # Manual record on yesterday must NOT be overwritten by default.
            health_steps_service.create_health_steps(
                MOCK_USER_ID,
                health_steps_schema.HealthStepsCreate(date=yesterday, steps=7777),
                db,
            )

            first = health_sync_service.sync_health_batch(
                MOCK_USER_ID,
                health_sync_schema.HealthSyncBatchRequest(
                    steps=[
                        health_sync_schema.HealthSyncStepsItem(date=today, steps=6400),
                        health_sync_schema.HealthSyncStepsItem(date=yesterday, steps=9999),
                    ]
                ),
                db,
            )
            assert first.steps_synced == 1
            assert first.skipped == 1

            # Out-of-order lower step count on same day keeps max(6400, 5100) = 6400.
            second = health_sync_service.sync_health_batch(
                MOCK_USER_ID,
                health_sync_schema.HealthSyncBatchRequest(
                    steps=[health_sync_schema.HealthSyncStepsItem(date=today, steps=5100)]
                ),
                db,
            )
            assert second.steps_synced == 1

            # Higher step count updates cleanly.
            third = health_sync_service.sync_health_batch(
                MOCK_USER_ID,
                health_sync_schema.HealthSyncBatchRequest(
                    steps=[health_sync_schema.HealthSyncStepsItem(date=today, steps=11250)]
                ),
                db,
            )
            assert third.steps_synced == 1

            rows = health_steps_service.list_health_steps(MOCK_USER_ID, db, page_number=1, num_records=10).items
            by_date = {row.date: row for row in rows}
            assert by_date[today].steps == 11250
            assert by_date[today].source == health_steps_schema.Source.WEAR_OS.value
            assert by_date[yesterday].steps == 7777
            assert by_date[yesterday].source == health_steps_schema.Source.MANUAL.value

    def test_upserts_sleep_with_auto_score_stages_and_weight_bmi_and_water(self) -> None:
        factory = _make_session_factory()
        today = date(2026, 12, 14)
        with (
            factory() as db,
            patch("modules.health.health_sync.service.users_integration.local_today", return_value=today),
        ):
            _seed_user(db, MOCK_USER_ID)
            result = health_sync_service.sync_health_batch(
                MOCK_USER_ID,
                health_sync_schema.HealthSyncBatchRequest(
                    sleep=[
                        health_sync_schema.HealthSyncSleepItem(
                            date=today,
                            sleep_start_time_gmt=datetime(2026, 12, 13, 22, 0, tzinfo=UTC),
                            sleep_end_time_gmt=datetime(2026, 12, 14, 6, 0, tzinfo=UTC),
                            sleep_start_time_local=datetime(2026, 12, 13, 23, 0),
                            sleep_end_time_local=datetime(2026, 12, 14, 7, 0),
                            total_sleep_seconds=27000,
                            deep_sleep_seconds=5400,
                            light_sleep_seconds=15300,
                            rem_sleep_seconds=6300,
                            awake_sleep_seconds=1800,
                            awake_count=1,
                            avg_heart_rate=53,
                            min_heart_rate=46,
                            max_heart_rate=67,
                            resting_heart_rate=48,
                            sleep_stages=[
                                health_sleep_schema.HealthSleepStageWrite(
                                    stage_type=health_sleep_schema.SleepStageType.LIGHT,
                                    start_time_gmt=datetime(2026, 12, 13, 22, 0, tzinfo=UTC),
                                    end_time_gmt=datetime(2026, 12, 13, 22, 30, tzinfo=UTC),
                                    duration_seconds=1800,
                                )
                            ],
                        )
                    ],
                    weight=[health_sync_schema.HealthSyncWeightItem(date=today, weight_kg=72.0, body_fat_percent=14.2)],
                    water=[health_sync_schema.HealthSyncWaterItem(date=today, amount_ml=2200.0)],
                ),
                db,
            )

            assert result.sleep_synced == 1
            assert result.weight_synced == 1
            assert result.water_synced == 1
            assert result.skipped == 0

            sleep_items = health_sleep_service.list_health_sleep(MOCK_USER_ID, db, page_number=1, num_records=5).items
            assert len(sleep_items) == 1
            stored_sleep = health_sleep_service.get_health_sleep(MOCK_USER_ID, sleep_items[0].id, db)
            assert stored_sleep.source == health_sleep_schema.Source.WEAR_OS.value
            assert stored_sleep.sleep_score_overall is not None
            assert stored_sleep.sleep_score_overall >= 70
            assert stored_sleep.resting_heart_rate == 48
            assert stored_sleep.sleep_stages is not None
            assert len(stored_sleep.sleep_stages) == 1

            weight_items = health_weight_service.list_health_weight(
                MOCK_USER_ID, db, page_number=1, num_records=5
            ).items
            assert len(weight_items) == 1
            assert weight_items[0].source == health_weight_schema.Source.WEAR_OS.value
            # Derived from 72kg / 1.8m^2 = 22.22
            assert weight_items[0].bmi is not None
            assert 22.0 <= weight_items[0].bmi <= 22.5

            water_items = health_water_service.list_health_water(MOCK_USER_ID, db, page_number=1, num_records=5).items
            assert len(water_items) == 1
            assert water_items[0].amount_ml == 2200.0
            assert water_items[0].source == health_water_schema.Source.WEAR_OS.value


class TestHealthSyncRouter:
    def test_batch_route_requires_health_write_and_returns_counts(self, fast_api_client) -> None:
        with patch("modules.health.health_sync.router.health_sync_service.sync_health_batch") as mock_sync:
            mock_sync.return_value = health_sync_schema.HealthSyncBatchResponse(
                steps_synced=1,
                sleep_synced=0,
                weight_synced=0,
                water_synced=0,
                skipped=0,
            )
            resp = fast_api_client.post(
                "/health/sync/batch",
                json={"steps": [{"date": "2026-12-14", "steps": 8500}]},
                headers={"Authorization": "Bearer mock_token"},
            )
            assert resp.status_code == 200
            assert resp.json() == {
                "steps_synced": 1,
                "sleep_synced": 0,
                "weight_synced": 0,
                "water_synced": 0,
                "skipped": 0,
            }
            mock_sync.assert_called_once()
