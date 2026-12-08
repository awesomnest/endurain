"""Unit tests for batch Immich activity photo summaries and owned activity window lookup."""

import uuid
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from tests._helpers.auth import MOCK_USER_ID

import modules.activities.activity.contracts as activity_contracts
import modules.activities.activity.integration_service as activity_integration
import modules.activities.activity.models as activity_models
import modules.immich.client_service as immich_client_service
import modules.immich.constants as immich_constants
import modules.immich.contracts as immich_contracts
import modules.immich.models as immich_models
import modules.immich.schema as immich_schema
import modules.immich.service as immich_service

_OTHER_USER_ID = uuid.UUID("99999999-9999-4999-8999-999999999999")


def _make_activity_and_immich_session() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    activity_models.Activity.__table__.create(bind=engine, checkfirst=True)
    immich_models.ImmichConnection.__table__.create(bind=engine, checkfirst=True)
    return sessionmaker(bind=engine)


def _make_raw_asset(asset_id: str, taken_at: datetime | None) -> immich_contracts.ImmichRawAsset:
    return immich_contracts.ImmichRawAsset(
        asset_id=asset_id,
        original_filename=None,
        taken_at=taken_at,
        latitude=None,
        longitude=None,
        width=None,
        height=None,
    )


def _make_activity_row(
    *,
    activity_id: uuid.UUID,
    user_id: uuid.UUID,
    name: str,
    start_time: datetime,
    end_time: datetime,
    total_elapsed_time: float = 3600.0,
    total_timer_time: float = 3500.0,
) -> activity_models.Activity:
    now = datetime(2026, 7, 14, 12, 0, tzinfo=UTC)
    return activity_models.Activity(
        id=activity_id,
        user_id=user_id,
        name=name,
        distance=25000,
        activity_type=1,
        start_time=start_time,
        end_time=end_time,
        total_elapsed_time=total_elapsed_time,
        total_timer_time=total_timer_time,
        created_at=now,
        visibility=0,
        hide_start_time=False,
        hide_location=False,
        hide_map=False,
        hide_hr=False,
        hide_power=False,
        hide_cadence=False,
        hide_elevation=False,
        hide_speed=False,
        hide_pace=False,
        hide_laps=False,
        hide_workout_sets_steps=False,
        hide_gear=False,
    )


class TestOwnedActivityTimeWindowsQuery:
    def test_filters_to_owner_and_deduplicates(self) -> None:
        factory = _make_activity_and_immich_session()
        owned_act = uuid.uuid4()
        other_user_act = uuid.uuid4()

        with factory() as db:
            db.add_all(
                [
                    _make_activity_row(
                        activity_id=owned_act,
                        user_id=MOCK_USER_ID,
                        name="Morning Ride",
                        start_time=datetime(2026, 7, 14, 8, 0, tzinfo=UTC),
                        end_time=datetime(2026, 7, 14, 9, 0, tzinfo=UTC),
                        total_elapsed_time=3600.0,
                        total_timer_time=3500.0,
                    ),
                    _make_activity_row(
                        activity_id=other_user_act,
                        user_id=_OTHER_USER_ID,
                        name="Friend Ride",
                        start_time=datetime(2026, 7, 14, 8, 30, tzinfo=UTC),
                        end_time=datetime(2026, 7, 14, 10, 0, tzinfo=UTC),
                    ),
                ]
            )
            db.commit()

            refs = activity_integration.list_owned_activity_time_windows(
                [owned_act, owned_act, other_user_act, uuid.uuid4()],
                MOCK_USER_ID,
                db,
            )

        assert len(refs) == 1
        assert refs[0].id == owned_act
        assert refs[0].total_elapsed_time == 3600.0
        assert refs[0].total_timer_time == 3500.0


class TestBatchPhotoSummariesService:
    @patch("modules.immich.client_service.search_photos_by_time_range")
    @patch("modules.immich.service.activity_integration.list_owned_activity_time_windows")
    def test_overlapping_windows_duration_fallbacks_and_chronological_top_3(
        self,
        mock_windows: MagicMock,
        mock_search: MagicMock,
        fernet_key: str,
        signing_secret: str,
        db_session: Session,
    ) -> None:
        immich_service.update_config(
            MOCK_USER_ID,
            immich_schema.ImmichConfigUpsert(
                server_url="http://192.168.1.50:2283",
                api_key="stored-key",  # type: ignore[arg-type]
                enabled=True,
                time_buffer_minutes=5,
            ),
            db_session,
        )

        act_ride = uuid.uuid4()
        act_brick_run = uuid.uuid4()
        act_default_dur = uuid.uuid4()
        act_no_photos = uuid.uuid4()

        mock_windows.return_value = [
            # Explicit end_time: 08:00-09:00 -> buffered 07:55-09:05
            activity_contracts.ActivityTimeWindowRef(
                id=act_ride,
                start_time=datetime(2026, 7, 14, 8, 0, tzinfo=UTC),
                end_time=datetime(2026, 7, 14, 9, 0, tzinfo=UTC),
            ),
            # Fallback to total_timer_time (1800s): 09:00-09:30 -> buffered 08:55-09:35 (overlaps ride 08:55-09:05)
            activity_contracts.ActivityTimeWindowRef(
                id=act_brick_run,
                start_time=datetime(2026, 7, 14, 9, 0, tzinfo=UTC),
                end_time=None,
                total_elapsed_time=None,
                total_timer_time=1800.0,
            ),
            # Fallback to DEFAULT_ACTIVITY_DURATION_SECONDS (3600s): 15:00-16:00 -> buffered 14:55-16:05
            activity_contracts.ActivityTimeWindowRef(
                id=act_default_dur,
                start_time=datetime(2026, 7, 14, 15, 0, tzinfo=UTC),
                end_time=None,
                total_elapsed_time=None,
                total_timer_time=None,
            ),
            # No photos in this window: 18:00-19:00
            activity_contracts.ActivityTimeWindowRef(
                id=act_no_photos,
                start_time=datetime(2026, 7, 14, 18, 0, tzinfo=UTC),
                end_time=datetime(2026, 7, 14, 19, 0, tzinfo=UTC),
            ),
        ]

        # Intentionally return unsorted assets + one gap photo + one asset with taken_at=None
        mock_search.return_value = [
            _make_raw_asset("a-transition", datetime(2026, 7, 14, 9, 2, tzinfo=UTC)),
            _make_raw_asset("a-ride-3", datetime(2026, 7, 14, 8, 40, tzinfo=UTC)),
            _make_raw_asset("a-ride-1", datetime(2026, 7, 14, 8, 10, tzinfo=UTC)),
            _make_raw_asset("a-ride-2", datetime(2026, 7, 14, 8, 25, tzinfo=UTC)),
            _make_raw_asset("a-gap", datetime(2026, 7, 14, 12, 0, tzinfo=UTC)),
            _make_raw_asset("a-no-timestamp", None),
            _make_raw_asset("a-evening", datetime(2026, 7, 14, 15, 45, tzinfo=UTC)),
        ]

        resp = immich_service.list_activity_photo_summaries(
            [act_ride, act_brick_run, act_default_dur, act_no_photos],
            MOCK_USER_ID,
            db_session,
        )

        assert resp.configured is True
        assert resp.enabled is True
        assert resp.error is None
        assert set(resp.summaries.keys()) == {str(act_ride), str(act_brick_run), str(act_default_dur)}

        # Two overlapping morning activities merge into one span [07:55, 09:35];
        # two disjoint afternoon/evening activities each get their own tight span.
        # Everyday non-activity photos between rides are never queried or truncated.
        assert mock_search.call_count == 3
        called_windows = sorted((call.args[2], call.args[3]) for call in mock_search.call_args_list)
        assert called_windows == [
            (datetime(2026, 7, 14, 7, 55, tzinfo=UTC), datetime(2026, 7, 14, 9, 35, tzinfo=UTC)),
            (datetime(2026, 7, 14, 14, 55, tzinfo=UTC), datetime(2026, 7, 14, 16, 5, tzinfo=UTC)),
            (datetime(2026, 7, 14, 17, 55, tzinfo=UTC), datetime(2026, 7, 14, 19, 5, tzinfo=UTC)),
        ]
        for call in mock_search.call_args_list:
            assert call.args[0] == "http://192.168.1.50:2283"
            assert call.args[1] == "stored-key"
            assert call.kwargs["size"] == immich_constants.SEARCH_PAGE_SIZE

        # act_ride has 4 photos (a-ride-1, a-ride-2, a-ride-3, a-transition) -> count=4, top 3 chronologically
        ride_summary = resp.summaries[str(act_ride)]
        assert ride_summary.count == 4
        assert len(ride_summary.thumbnails) == 3
        assert ride_summary.thumbnails[0].startswith("/api/v1/immich/assets/a-ride-1/thumbnail?t=")
        assert ride_summary.thumbnails[1].startswith("/api/v1/immich/assets/a-ride-2/thumbnail?t=")
        assert ride_summary.thumbnails[2].startswith("/api/v1/immich/assets/a-ride-3/thumbnail?t=")

        # act_brick_run shares the transition photo inside its buffer
        run_summary = resp.summaries[str(act_brick_run)]
        assert run_summary.count == 1
        assert len(run_summary.thumbnails) == 1
        assert run_summary.thumbnails[0].startswith("/api/v1/immich/assets/a-transition/thumbnail?t=")

        # act_default_dur matched via 3600s fallback
        default_summary = resp.summaries[str(act_default_dur)]
        assert default_summary.count == 1
        assert default_summary.thumbnails[0].startswith("/api/v1/immich/assets/a-evening/thumbnail?t=")

    @patch("modules.immich.client_service.search_photos_by_time_range")
    @patch("modules.immich.service.activity_integration.list_owned_activity_time_windows")
    def test_degrades_gracefully_on_immich_error(
        self,
        mock_windows: MagicMock,
        mock_search: MagicMock,
        fernet_key: str,
        db_session: Session,
    ) -> None:
        immich_service.update_config(
            MOCK_USER_ID,
            immich_schema.ImmichConfigUpsert(
                server_url="http://192.168.1.50:2283",
                api_key="stored-key",  # type: ignore[arg-type]
                enabled=True,
            ),
            db_session,
        )
        act_id = uuid.uuid4()
        mock_windows.return_value = [
            activity_contracts.ActivityTimeWindowRef(
                id=act_id,
                start_time=datetime(2026, 7, 14, 8, 0, tzinfo=UTC),
                end_time=datetime(2026, 7, 14, 9, 0, tzinfo=UTC),
            )
        ]
        mock_search.side_effect = immich_client_service.ImmichConnectionError("Could not reach Immich server: timeout")

        resp = immich_service.list_activity_photo_summaries([act_id], MOCK_USER_ID, db_session)
        assert resp.configured is True
        assert resp.enabled is True
        assert resp.summaries == {}
        assert resp.error == "Could not reach Immich server: timeout"
