"""Unit and SQLite integration tests for Wahoo activity sync, CAS token rotation, and key rotation."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session, sessionmaker

import core.cryptography as core_cryptography
import core.exceptions as core_exceptions
import core.file_uploads as file_uploads
import modules.activities.activity_ingestion.contracts as activity_ingestion_contracts
import modules.activities.activity_ingestion.provider_registry as provider_registry
import modules.wahoo.activity_service as wahoo_activity_service
import modules.wahoo.client_service as wahoo_client_service
import modules.wahoo.contracts as wahoo_contracts
import modules.wahoo.crud as wahoo_crud
import modules.wahoo.integration_service as wahoo_integration_service
import modules.wahoo.scheduled_jobs as wahoo_scheduled_jobs

_USER_ID = uuid.UUID("00000000-0000-4000-8000-000000000042")


def _seed_linked_connection(
    factory: sessionmaker[Session],
    user_id: uuid.UUID = _USER_ID,
    *,
    access_token: str | None = None,
    refresh_token: str | None = None,
    expires_at: datetime | None = None,
    wahoo_user_id: str = "wahoo-99",
) -> wahoo_contracts.WahooConnectionRecord:
    expiry = expires_at or (datetime.now(UTC) + timedelta(hours=2))
    resolved_access = access_token or "acc-initial"
    resolved_refresh = refresh_token or "ref-initial"
    with factory() as db:
        wahoo_crud.upsert_client_credentials(user_id, "client-id-1", "client-secret-1", db, if_match='"0"')
        record = wahoo_crud.store_tokens(user_id, resolved_access, resolved_refresh, expiry, wahoo_user_id, db)
        db.commit()
        return record


class _SessionTracker:
    """Wraps a real SQLite sessionmaker and tracks concurrently open DB sessions."""

    def __init__(self, inner: sessionmaker[Session]) -> None:
        self._inner = inner
        self.open_count = 0

    def __call__(self) -> "_TrackedSessionCtx":
        return _TrackedSessionCtx(self, self._inner())


class _TrackedSessionCtx:
    def __init__(self, tracker: _SessionTracker, session: Session) -> None:
        self._tracker = tracker
        self._session = session

    def __enter__(self) -> Session:
        self._tracker.open_count += 1
        return self._session

    def __exit__(self, exc_type, exc, tb) -> bool:
        try:
            return self._session.__exit__(exc_type, exc, tb)
        finally:
            self._tracker.open_count -= 1


class TestFetchWindow:
    def test_unlinked_user_returns_none_without_http_calls(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
        monkeypatch: pytest.MonkeyPatch,
    ):
        monkeypatch.setattr(wahoo_activity_service.core_database, "SessionLocal", sqlite_session_factory)
        with patch.object(wahoo_client_service, "list_workouts") as list_mock:
            result = wahoo_activity_service.fetch_window(
                _USER_ID,
                datetime(2026, 6, 1, tzinfo=UTC),
                datetime(2026, 6, 2, tzinfo=UTC),
            )

        assert result is None
        list_mock.assert_not_called()

    def test_fetches_window_downloads_outside_db_tx_validates_and_ingests(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
        monkeypatch: pytest.MonkeyPatch,
    ):
        _seed_linked_connection(sqlite_session_factory)
        tracker = _SessionTracker(sqlite_session_factory)
        monkeypatch.setattr(wahoo_activity_service.core_database, "SessionLocal", tracker)

        open_during_http: list[int] = []
        open_during_ingest: list[int] = []

        page_1 = wahoo_contracts.WahooWorkoutPage(
            workouts=[
                {
                    "id": 101,
                    "name": "Outside Future",
                    "starts": "2026-06-05T10:00:00Z",
                    "workout_summary": {"file": {"url": "https://cdn.wahooligan.com/101.fit"}},
                },
                {
                    "id": 102,
                    "name": "Morning Intervals",
                    "starts": "2026-06-02T08:30:00Z",
                    "workout_summary": {"file": {"url": "https://cdn.wahooligan.com/102.fit"}},
                },
                {
                    "id": 103,
                    "name": "No File Workout",
                    "starts": "2026-06-02T07:00:00Z",
                    "workout_summary": None,
                },
            ],
            total=4,
            page=1,
            per_page=3,
        )
        page_2 = wahoo_contracts.WahooWorkoutPage(
            workouts=[
                {
                    "id": 100,
                    "name": "Before Window",
                    "starts": "2026-05-20T09:00:00Z",
                    "workout_summary": {"file": {"url": "https://cdn.wahooligan.com/100.fit"}},
                }
            ],
            total=4,
            page=2,
            per_page=3,
        )

        def _list_workouts(access_token: str, *, page: int = 1, per_page: int = 30):
            open_during_http.append(tracker.open_count)
            assert access_token == "acc-initial"
            return page_1 if page == 1 else page_2

        def _download_fit(url: str) -> bytes:
            open_during_http.append(tracker.open_count)
            assert url == "https://cdn.wahooligan.com/102.fit"
            return b"fit-binary-payload"

        fake_activity = MagicMock(name="ActivityRead")
        ingested_sources: list[activity_ingestion_contracts.UploadSource] = []

        def _ingest(*, user_id, file_path, db, source):
            open_during_ingest.append(tracker.open_count)
            assert user_id == _USER_ID
            assert file_path.endswith("102.fit")
            ingested_sources.append(source)
            return [fake_activity]

        with (
            patch.object(wahoo_client_service, "list_workouts", side_effect=_list_workouts),
            patch.object(wahoo_client_service, "download_fit_file", side_effect=_download_fit),
            patch.object(
                wahoo_activity_service.file_uploads,
                "save_validated_bytes_sync",
                side_effect=lambda data, *, kind, upload_dir, filename: (
                    f"{upload_dir}/{filename}"
                    if kind is file_uploads.UploadKind.ACTIVITY
                    else (_ for _ in ()).throw(AssertionError("wrong upload kind"))
                ),
            ),
            patch.object(
                wahoo_activity_service.activity_ingestion_integration,
                "ingest_activity_file",
                side_effect=_ingest,
            ),
        ):
            result = wahoo_activity_service.fetch_window(
                _USER_ID,
                datetime(2026, 6, 1, 0, 0, tzinfo=UTC),
                datetime(2026, 6, 3, 23, 59, tzinfo=UTC),
            )

        assert result == [fake_activity]
        assert open_during_http == [0, 0, 0]
        assert open_during_ingest == [1]
        assert ingested_sources == [activity_ingestion_contracts.UploadSource(activity_name="Morning Intervals")]

        with sqlite_session_factory() as db:
            refreshed = wahoo_crud.get_connection_by_user_id(_USER_ID, db)
            assert refreshed is not None
            assert refreshed.last_synced_at is not None

    def test_refreshes_expiring_token_and_persists_rotated_tokens_via_cas(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
        monkeypatch: pytest.MonkeyPatch,
    ):
        _seed_linked_connection(
            sqlite_session_factory,
            expires_at=datetime.now(UTC) + timedelta(minutes=2),
        )
        tracker = _SessionTracker(sqlite_session_factory)
        monkeypatch.setattr(wahoo_activity_service.core_database, "SessionLocal", tracker)

        new_expiry = datetime.now(UTC) + timedelta(hours=3)
        open_during_refresh: list[int] = []

        def _refresh(client_id: str, client_secret: str, refresh_token: str):
            open_during_refresh.append(tracker.open_count)
            assert (client_id, client_secret, refresh_token) == ("client-id-1", "client-secret-1", "ref-initial")
            return wahoo_contracts.WahooTokenPayload(
                access_token="acc-rotated",
                refresh_token="ref-rotated",
                expires_at=new_expiry,
            )

        with (
            patch.object(wahoo_client_service, "refresh_access_token", side_effect=_refresh),
            patch.object(
                wahoo_client_service,
                "list_workouts",
                return_value=wahoo_contracts.WahooWorkoutPage(workouts=[], total=0, page=1, per_page=30),
            ) as list_mock,
        ):
            result = wahoo_activity_service.fetch_window(
                _USER_ID,
                datetime(2026, 6, 1, tzinfo=UTC),
                datetime(2026, 6, 2, tzinfo=UTC),
            )

        assert result is None
        assert open_during_refresh == [0]
        assert list_mock.call_args.args[0] == "acc-rotated"

        with sqlite_session_factory() as db:
            stored = wahoo_crud.get_connection_by_user_id(_USER_ID, db)
            assert stored is not None
            assert core_cryptography.decrypt_token_fernet(stored.access_token) == "acc-rotated"
            assert core_cryptography.decrypt_token_fernet(stored.refresh_token) == "ref-rotated"

    def test_cas_token_update_refuses_stale_refresh_token(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
    ):
        initial = _seed_linked_connection(sqlite_session_factory)
        assert initial.refresh_token is not None

        with sqlite_session_factory() as db:
            first_ok = wahoo_crud.replace_tokens_if_refresh_token(
                _USER_ID,
                initial.refresh_token,
                "acc-winner",
                "ref-winner",
                datetime.now(UTC) + timedelta(hours=2),
                db,
            )
            db.commit()

        with sqlite_session_factory() as db:
            second_ok = wahoo_crud.replace_tokens_if_refresh_token(
                _USER_ID,
                initial.refresh_token,
                "acc-loser",
                "ref-loser",
                datetime.now(UTC) + timedelta(hours=2),
                db,
            )
            db.commit()

        assert first_ok is True
        assert second_ok is False
        with sqlite_session_factory() as db:
            stored = wahoo_crud.get_connection_by_user_id(_USER_ID, db)
            assert stored is not None
            assert core_cryptography.decrypt_token_fernet(stored.access_token) == "acc-winner"
            assert core_cryptography.decrypt_token_fernet(stored.refresh_token) == "ref-winner"

    def test_401_revoked_clears_tokens_and_preserves_client_credentials(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
        monkeypatch: pytest.MonkeyPatch,
    ):
        _seed_linked_connection(sqlite_session_factory)
        monkeypatch.setattr(wahoo_activity_service.core_database, "SessionLocal", sqlite_session_factory)

        with patch.object(
            wahoo_client_service,
            "list_workouts",
            side_effect=wahoo_client_service.WahooTokenRevokedError("revoked"),
        ):
            result = wahoo_activity_service.fetch_window(
                _USER_ID,
                datetime(2026, 6, 1, tzinfo=UTC),
                datetime(2026, 6, 2, tzinfo=UTC),
            )

        assert result is None
        with sqlite_session_factory() as db:
            stored = wahoo_crud.get_connection_by_user_id(_USER_ID, db)
            assert stored is not None
            assert stored.client_id is not None
            assert stored.client_secret is not None
            assert stored.access_token is None
            assert stored.refresh_token is None
            assert stored.wahoo_user_id is None

    def test_429_propagates_and_does_not_advance_last_synced_at(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
        monkeypatch: pytest.MonkeyPatch,
    ):
        _seed_linked_connection(sqlite_session_factory)
        monkeypatch.setattr(wahoo_activity_service.core_database, "SessionLocal", sqlite_session_factory)
        retry_at = datetime.now(UTC) + timedelta(minutes=2)

        with (
            patch.object(
                wahoo_client_service,
                "list_workouts",
                side_effect=core_exceptions.TooManyRequestsError(
                    "limited", scope=core_exceptions.TooManyRequestsScope.PROVIDER, retry_at=retry_at
                ),
            ),
            pytest.raises(core_exceptions.TooManyRequestsError) as exc_info,
        ):
            wahoo_activity_service.fetch_window(
                _USER_ID,
                datetime(2026, 6, 1, tzinfo=UTC),
                datetime(2026, 6, 2, tzinfo=UTC),
            )

        assert exc_info.value.retry_at == retry_at
        with sqlite_session_factory() as db:
            stored = wahoo_crud.get_connection_by_user_id(_USER_ID, db)
            assert stored is not None
            assert stored.last_synced_at is None

    def test_invalid_fit_skips_file_and_continues_window(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
        monkeypatch: pytest.MonkeyPatch,
    ):
        _seed_linked_connection(sqlite_session_factory)
        monkeypatch.setattr(wahoo_activity_service.core_database, "SessionLocal", sqlite_session_factory)

        page = wahoo_contracts.WahooWorkoutPage(
            workouts=[
                {
                    "id": 201,
                    "name": "Bad FIT",
                    "starts": "2026-06-02T09:00:00Z",
                    "workout_summary": {"file": {"url": "https://cdn.wahooligan.com/201.fit"}},
                },
                {
                    "id": 202,
                    "name": "Good FIT",
                    "starts": "2026-06-02T10:00:00Z",
                    "workout_summary": {"file": {"url": "https://cdn.wahooligan.com/202.fit"}},
                },
            ],
            total=2,
            page=1,
            per_page=30,
        )
        good_activity = MagicMock(name="GoodActivity")

        def _validate(data: bytes, *, kind, upload_dir: str, filename: str) -> str:
            if filename == "201.fit":
                raise core_exceptions.UnsupportedMediaTypeError("corrupt")
            return f"{upload_dir}/{filename}"

        with (
            patch.object(wahoo_client_service, "list_workouts", return_value=page),
            patch.object(wahoo_client_service, "download_fit_file", return_value=b"bytes"),
            patch.object(wahoo_activity_service.file_uploads, "save_validated_bytes_sync", side_effect=_validate),
            patch.object(
                wahoo_activity_service.activity_ingestion_integration,
                "ingest_activity_file",
                return_value=[good_activity],
            ),
        ):
            result = wahoo_activity_service.fetch_window(
                _USER_ID,
                datetime(2026, 6, 1, tzinfo=UTC),
                datetime(2026, 6, 3, tzinfo=UTC),
            )

        assert result == [good_activity]


class TestIntegrationAndKeyRotation:
    def test_register_activity_provider_and_linked_user_ids_pagination(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
        monkeypatch: pytest.MonkeyPatch,
    ):
        monkeypatch.setattr(
            wahoo_integration_service.wahoo_service.core_database, "SessionLocal", sqlite_session_factory
        )
        u1 = uuid.UUID("00000000-0000-4000-8000-000000000001")
        u2 = uuid.UUID("00000000-0000-4000-8000-000000000002")
        u3 = uuid.UUID("00000000-0000-4000-8000-000000000003")
        _seed_linked_connection(sqlite_session_factory, user_id=u2)
        _seed_linked_connection(sqlite_session_factory, user_id=u1)
        # Unlinked user (client configured only) must not appear.
        with sqlite_session_factory() as db:
            wahoo_crud.upsert_client_credentials(u3, "cid", "csec", db, if_match='"0"')
            db.commit()

        wahoo_integration_service.register_activity_provider()
        provider = provider_registry.get("wahoo")
        assert provider is not None
        assert provider.fetch_window is wahoo_activity_service.fetch_window

        page_one = provider.linked_user_ids(None, 1)
        page_two = provider.linked_user_ids(page_one[-1], 10)
        assert page_one == [u1]
        assert page_two == [u2]

    def test_scheduled_reencrypt_rotates_all_encrypted_columns(
        self,
        sqlite_session_factory: sessionmaker[Session],
        monkeypatch: pytest.MonkeyPatch,
    ):
        old_key = Fernet.generate_key().decode()
        new_key = Fernet.generate_key().decode()
        monkeypatch.setenv("FERNET_KEY", old_key)
        original = _seed_linked_connection(sqlite_session_factory)

        monkeypatch.setenv("FERNET_KEY", f"{new_key},{old_key}")
        monkeypatch.setattr(wahoo_scheduled_jobs.core_database, "SessionLocal", sqlite_session_factory)
        wahoo_scheduled_jobs.reencrypt_stored_secrets()

        # Verify decryption succeeds using ONLY the new primary key.
        monkeypatch.setenv("FERNET_KEY", new_key)
        with sqlite_session_factory() as db:
            rotated = wahoo_crud.get_connection_by_user_id(_USER_ID, db)
            assert rotated is not None
            assert rotated.client_id != original.client_id
            assert rotated.client_secret != original.client_secret
            assert rotated.access_token != original.access_token
            assert rotated.refresh_token != original.refresh_token
            assert core_cryptography.decrypt_token_fernet(rotated.client_id) == "client-id-1"
            assert core_cryptography.decrypt_token_fernet(rotated.client_secret) == "client-secret-1"
            assert core_cryptography.decrypt_token_fernet(rotated.access_token) == "acc-initial"
            assert core_cryptography.decrypt_token_fernet(rotated.refresh_token) == "ref-initial"
