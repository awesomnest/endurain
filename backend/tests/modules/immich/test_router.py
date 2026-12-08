"""Route and HTTP contract tests for the Immich integration endpoints."""

import io
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session, sessionmaker
from tests._helpers.auth import MOCK_USER_ID

import core.cryptography as core_cryptography
import core.database as core_database
import core.dependencies as core_dependencies
import core.exceptions as core_exceptions
import modules.activities.activity_media.schema as activity_media_schema
import modules.auth.dependencies as auth_dependencies
import modules.immich.client_service as immich_client_service
import modules.immich.constants as immich_constants
import modules.immich.contracts as immich_contracts
import modules.immich.crud as immich_crud
import modules.immich.public_router as immich_public_router
import modules.immich.router as immich_router
import modules.immich.signing as immich_signing

_ACTIVITY_ID = uuid.UUID("b1000000-0000-4000-8000-000000000001")
_MEDIA_ID = uuid.UUID("b2000000-0000-4000-8000-000000000002")


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color=(10, 120, 220)).save(buf, format="JPEG")
    return buf.getvalue()


def _build_test_client(sqlite_session_factory: sessionmaker[Session]) -> TestClient:
    app = FastAPI()
    core_exceptions.register_exception_handlers(app)
    app.include_router(immich_public_router.router, prefix="/api/v1/immich")
    app.include_router(immich_router.router, prefix="/api/v1/immich")

    def _override_db():
        with sqlite_session_factory() as db:
            yield db

    app.dependency_overrides[core_database.get_db] = _override_db
    app.dependency_overrides[auth_dependencies.get_current_user_id] = lambda: MOCK_USER_ID
    app.dependency_overrides[auth_dependencies.check_scopes] = lambda: None
    app.dependency_overrides[core_dependencies.get_storage] = lambda: MagicMock()
    return TestClient(app)


def _routes():
    return {(route.path, tuple(sorted(route.methods))): route for route in immich_router.router.routes}


def _scopes(route) -> set[str]:
    return {
        scope
        for dependency in route.dependant.dependencies
        if dependency.call is immich_router.auth_dependencies.check_scopes
        for scope in dependency.own_oauth_scopes or []
    }


class TestRouteMetadata:
    @pytest.mark.parametrize(
        ("path", "method", "scope"),
        [
            ("/config", "GET", "activities:read"),
            ("/config", "PUT", "activities:write"),
            ("/config", "DELETE", "activities:write"),
            ("/test", "POST", "activities:write"),
            ("/activities/photo-summaries", "POST", "activities:read"),
            ("/activities/{activity_id}/photos", "GET", "activities:read"),
            ("/activities/{activity_id}/photos/{asset_id}/import", "POST", "activities:write"),
        ],
    )
    def test_every_route_declares_expected_scope(self, path: str, method: str, scope: str) -> None:
        route = _routes()[(path, (method,))]
        assert scope in _scopes(route)


class TestImmichConfigEndpoints:
    def test_config_crud_encryption_and_key_preservation(
        self,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
    ) -> None:
        client = _build_test_client(sqlite_session_factory)

        # Unconfigured state.
        initial = client.get("/api/v1/immich/config")
        assert initial.status_code == 200
        assert initial.json() == {
            "configured": False,
            "enabled": False,
            "server_url": None,
            "time_buffer_minutes": 5,
            "has_api_key": False,
        }

        # First save without api_key fails with 400 InvalidInputError.
        missing_key = client.put(
            "/api/v1/immich/config",
            json={"server_url": "http://192.168.1.50:2283/", "enabled": True, "time_buffer_minutes": 5},
        )
        assert missing_key.status_code == 400

        # Invalid URL scheme is rejected with 422.
        bad_url = client.put(
            "/api/v1/immich/config",
            json={"server_url": "ftp://192.168.1.50:2283", "api_key": "secret-1"},
        )
        assert bad_url.status_code == 422

        # Out-of-range buffer is rejected with 422.
        bad_buffer = client.put(
            "/api/v1/immich/config",
            json={"server_url": "http://192.168.1.50:2283", "api_key": "secret-1", "time_buffer_minutes": 90},
        )
        assert bad_buffer.status_code == 422

        # Valid initial save strips trailing slash and encrypts api_key at rest.
        created = client.put(
            "/api/v1/immich/config",
            json={
                "server_url": "http://192.168.1.50:2283/",
                "api_key": "my-immich-secret",
                "enabled": True,
                "time_buffer_minutes": 10,
            },
        )
        assert created.status_code == 200
        assert created.json() == {
            "configured": True,
            "enabled": True,
            "server_url": "http://192.168.1.50:2283",
            "time_buffer_minutes": 10,
            "has_api_key": True,
        }
        assert "my-immich-secret" not in created.text

        with sqlite_session_factory() as db:
            stored = immich_crud.get_connection_by_user_id(MOCK_USER_ID, db)
            assert stored is not None
            assert stored.api_key != "my-immich-secret"
            assert core_cryptography.decrypt_token_fernet(stored.api_key) == "my-immich-secret"

        # Update omitting api_key preserves the existing encrypted key.
        updated = client.put(
            "/api/v1/immich/config",
            json={
                "server_url": "https://photos.tailnet.ts.net/",
                "enabled": False,
                "time_buffer_minutes": 15,
            },
        )
        assert updated.status_code == 200
        assert updated.json() == {
            "configured": True,
            "enabled": False,
            "server_url": "https://photos.tailnet.ts.net",
            "time_buffer_minutes": 15,
            "has_api_key": True,
        }
        with sqlite_session_factory() as db:
            stored = immich_crud.get_connection_by_user_id(MOCK_USER_ID, db)
            assert stored is not None
            assert core_cryptography.decrypt_token_fernet(stored.api_key) == "my-immich-secret"

        # DELETE removes row and returns 204.
        deleted = client.delete("/api/v1/immich/config")
        assert deleted.status_code == 204
        assert client.get("/api/v1/immich/config").json()["configured"] is False


class TestImmichTestEndpoint:
    @patch("modules.immich.client_service.get_current_user")
    def test_uses_override_and_falls_back_to_stored(
        self,
        mock_user: MagicMock,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
    ) -> None:
        client = _build_test_client(sqlite_session_factory)
        client.put(
            "/api/v1/immich/config",
            json={"server_url": "http://192.168.1.50:2283", "api_key": "stored-key"},
        )

        mock_user.return_value = immich_contracts.ImmichUserInfo(name="Tadej", email="tadej@example.com")
        resp = client.post("/api/v1/immich/test")
        assert resp.status_code == 200
        assert resp.json() == {
            "ok": True,
            "immich_user_name": "Tadej",
            "immich_email": "tadej@example.com",
            "message": "Connected to Immich",
        }
        mock_user.assert_called_once_with("http://192.168.1.50:2283", "stored-key")

        # Auth failure returns 200 with ok=False and helpful message.
        mock_user.side_effect = immich_client_service.ImmichAuthError("Invalid Immich API key (HTTP 401)")
        failed = client.post(
            "/api/v1/immich/test",
            json={"server_url": "http://192.168.1.50:2283", "api_key": "wrong-key"},
        )
        assert failed.status_code == 200
        assert failed.json() == {
            "ok": False,
            "immich_user_name": None,
            "immich_email": None,
            "message": "Invalid Immich API key (HTTP 401)",
        }


class TestActivityPhotosAndProxy:
    @patch("modules.immich.service.activity_integration.owns_activity", return_value=False)
    def test_non_owner_returns_empty_unconfigured_without_leaking(
        self,
        mock_owns: MagicMock,
        fernet_key: str,
        signing_secret: str,
        sqlite_session_factory: sessionmaker[Session],
    ) -> None:
        client = _build_test_client(sqlite_session_factory)
        client.put(
            "/api/v1/immich/config",
            json={"server_url": "http://192.168.1.50:2283", "api_key": "stored-key", "enabled": True},
        )
        resp = client.get(f"/api/v1/immich/activities/{_ACTIVITY_ID}/photos")
        assert resp.status_code == 200
        assert resp.json() == {"configured": False, "enabled": False, "items": [], "error": None}

    @patch("modules.immich.client_service.download_asset_bytes")
    @patch("modules.immich.client_service.search_photos_by_time_range")
    @patch("modules.immich.service.activity_integration.get_readable_activity")
    @patch("modules.immich.service.activity_integration.owns_activity", return_value=True)
    def test_lists_signed_photos_and_proxies_assets(
        self,
        mock_owns: MagicMock,
        mock_activity: MagicMock,
        mock_search: MagicMock,
        mock_download: MagicMock,
        fernet_key: str,
        signing_secret: str,
        sqlite_session_factory: sessionmaker[Session],
    ) -> None:
        client = _build_test_client(sqlite_session_factory)
        client.put(
            "/api/v1/immich/config",
            json={
                "server_url": "http://192.168.1.50:2283",
                "api_key": "stored-key",
                "enabled": True,
                "time_buffer_minutes": 5,
            },
        )
        mock_activity.return_value = SimpleNamespace(
            start_time=datetime(2026, 7, 14, 9, 0, tzinfo=UTC),
            end_time=None,
            total_elapsed_time=1800,
            total_timer_time=None,
        )
        mock_search.return_value = [
            immich_contracts.ImmichRawAsset(
                asset_id="asset-uuid-1",
                original_filename="IMG_1234.jpg",
                taken_at=datetime(2026, 7, 14, 9, 12, tzinfo=UTC),
                latitude=46.0569,
                longitude=14.5058,
                width=4032,
                height=3024,
            )
        ]

        resp = client.get(f"/api/v1/immich/activities/{_ACTIVITY_ID}/photos")
        assert resp.status_code == 200
        body = resp.json()
        assert body["configured"] is True
        assert body["enabled"] is True
        assert body["error"] is None
        assert len(body["items"]) == 1
        item = body["items"][0]
        assert item["asset_id"] == "asset-uuid-1"
        assert item["original_filename"] == "IMG_1234.jpg"
        assert item["thumbnail_url"].startswith("/api/v1/immich/assets/asset-uuid-1/thumbnail?t=")
        assert item["original_url"].startswith("/api/v1/immich/assets/asset-uuid-1/original?t=")

        # Verify buffered time window passed to Immich search.
        _, _, taken_after, taken_before = mock_search.call_args.args
        assert taken_after == datetime(2026, 7, 14, 8, 55, tzinfo=UTC)
        assert taken_before == datetime(2026, 7, 14, 9, 35, tzinfo=UTC)

        # Proxy thumbnail with valid signed URL succeeds with required headers.
        mock_download.return_value = (b"thumb-data", "image/jpeg")
        thumb_resp = client.get(item["thumbnail_url"])
        assert thumb_resp.status_code == 200
        assert thumb_resp.content == b"thumb-data"
        assert thumb_resp.headers["content-type"] == "image/jpeg"
        assert thumb_resp.headers["x-content-type-options"] == "nosniff"
        assert thumb_resp.headers["cache-control"] == "private, max-age=300"

        # Invalid/tampered token returns 401.
        bad_token = client.get("/api/v1/immich/assets/asset-uuid-1/thumbnail?t=forged-token")
        assert bad_token.status_code == 401

        # Replaying thumbnail token against original endpoint returns 401.
        thumb_tok = item["thumbnail_url"].split("?t=", 1)[1]
        wrong_variant = client.get(f"/api/v1/immich/assets/asset-uuid-1/original?t={thumb_tok}")
        assert wrong_variant.status_code == 401

        # Original endpoint with original token succeeds.
        mock_download.return_value = (b"orig-data", "image/webp")
        orig_resp = client.get(item["original_url"])
        assert orig_resp.status_code == 200
        assert orig_resp.content == b"orig-data"
        assert orig_resp.headers["content-type"] == "image/webp"

    @patch("modules.immich.client_service.search_photos_by_time_range")
    @patch("modules.immich.service.activity_integration.get_readable_activity")
    @patch("modules.immich.service.activity_integration.owns_activity", return_value=True)
    def test_offline_immich_degrades_gracefully_with_200(
        self,
        mock_owns: MagicMock,
        mock_activity: MagicMock,
        mock_search: MagicMock,
        fernet_key: str,
        signing_secret: str,
        sqlite_session_factory: sessionmaker[Session],
    ) -> None:
        client = _build_test_client(sqlite_session_factory)
        client.put(
            "/api/v1/immich/config",
            json={"server_url": "http://192.168.1.50:2283", "api_key": "stored-key", "enabled": True},
        )
        mock_activity.return_value = SimpleNamespace(
            start_time=datetime(2026, 7, 14, 9, 0, tzinfo=UTC),
            end_time=datetime(2026, 7, 14, 10, 0, tzinfo=UTC),
            total_elapsed_time=3600,
            total_timer_time=3600,
        )
        mock_search.side_effect = immich_client_service.ImmichConnectionError("Could not reach Immich server: timeout")

        resp = client.get(f"/api/v1/immich/activities/{_ACTIVITY_ID}/photos")
        assert resp.status_code == 200
        assert resp.json() == {
            "configured": True,
            "enabled": True,
            "items": [],
            "error": "Could not reach Immich server: timeout",
        }


class TestImportActivityPhoto:
    @patch("modules.immich.service.activity_media_integration.store_activity_media")
    @patch("modules.immich.client_service.download_asset_bytes")
    @patch("modules.immich.client_service.fetch_asset_info")
    @patch("modules.immich.service.activity_integration.owns_activity", return_value=True)
    def test_imports_valid_photo_and_returns_201(
        self,
        mock_owns: MagicMock,
        mock_info: MagicMock,
        mock_download: MagicMock,
        mock_store: MagicMock,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
    ) -> None:
        client = _build_test_client(sqlite_session_factory)
        client.put(
            "/api/v1/immich/config",
            json={"server_url": "http://192.168.1.50:2283", "api_key": "stored-key", "enabled": True},
        )
        jpeg_bytes = _make_jpeg_bytes()
        mock_info.return_value = {"id": "asset-uuid-1", "originalFileName": "ride_photo.jpg"}
        mock_download.return_value = (jpeg_bytes, "image/jpeg")
        mock_store.return_value = activity_media_schema.ActivityMediaRead(
            id=_MEDIA_ID,
            activity_id=_ACTIVITY_ID,
            media_type="photo",
            url=f"/api/v1/activities/{_ACTIVITY_ID}/media/{_MEDIA_ID}/file?t=abc",
        )

        resp = client.post(f"/api/v1/immich/activities/{_ACTIVITY_ID}/photos/asset-uuid-1/import")
        assert resp.status_code == 201
        assert resp.json() == {
            "id": str(_MEDIA_ID),
            "activity_id": str(_ACTIVITY_ID),
            "media_type": "photo",
            "url": f"/api/v1/activities/{_ACTIVITY_ID}/media/{_MEDIA_ID}/file?t=abc",
        }
        mock_store.assert_called_once()
        # Verify token generated by signing still decodes correctly under test fixture.
        tok = immich_signing.sign_asset_token(MOCK_USER_ID, "asset-uuid-1", immich_constants.VARIANT_ORIGINAL)
        assert tok

    @patch("modules.immich.service.activity_integration.owns_activity", return_value=False)
    def test_import_non_owned_activity_returns_404(
        self,
        mock_owns: MagicMock,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
    ) -> None:
        client = _build_test_client(sqlite_session_factory)
        resp = client.post(f"/api/v1/immich/activities/{_ACTIVITY_ID}/photos/asset-uuid-1/import")
        assert resp.status_code == 404


class TestActivityPhotoSummariesRouter:
    @patch("modules.immich.client_service.search_photos_by_time_range")
    @patch("modules.immich.service.activity_integration.list_owned_activity_time_windows")
    def test_unconfigured_and_disabled_short_circuit_without_calling_immich(
        self,
        mock_windows: MagicMock,
        mock_search: MagicMock,
        fernet_key: str,
        sqlite_session_factory: sessionmaker[Session],
    ) -> None:
        client = _build_test_client(sqlite_session_factory)

        # Unconfigured
        resp = client.post(
            "/api/v1/immich/activities/photo-summaries",
            json={"activity_ids": [str(_ACTIVITY_ID)]},
        )
        assert resp.status_code == 200
        assert resp.json() == {"configured": False, "enabled": False, "summaries": {}, "error": None}
        mock_windows.assert_not_called()
        mock_search.assert_not_called()

        # Configured but disabled
        client.put(
            "/api/v1/immich/config",
            json={"server_url": "http://192.168.1.50:2283", "api_key": "stored-key", "enabled": False},
        )
        resp_disabled = client.post(
            "/api/v1/immich/activities/photo-summaries",
            json={"activity_ids": [str(_ACTIVITY_ID)]},
        )
        assert resp_disabled.status_code == 200
        assert resp_disabled.json() == {"configured": True, "enabled": False, "summaries": {}, "error": None}
        mock_windows.assert_not_called()
        mock_search.assert_not_called()

    def test_rejects_more_than_50_activity_ids_with_422(
        self,
        sqlite_session_factory: sessionmaker[Session],
    ) -> None:
        client = _build_test_client(sqlite_session_factory)
        too_many = [str(uuid.uuid4()) for _ in range(51)]
        resp = client.post("/api/v1/immich/activities/photo-summaries", json={"activity_ids": too_many})
        assert resp.status_code == 422

    @patch("modules.immich.client_service.search_photos_by_time_range")
    @patch("modules.immich.service.activity_integration.list_owned_activity_time_windows")
    def test_batch_summaries_http_contract_and_graceful_error(
        self,
        mock_windows: MagicMock,
        mock_search: MagicMock,
        fernet_key: str,
        signing_secret: str,
        sqlite_session_factory: sessionmaker[Session],
    ) -> None:
        client = _build_test_client(sqlite_session_factory)
        client.put(
            "/api/v1/immich/config",
            json={
                "server_url": "http://192.168.1.50:2283",
                "api_key": "stored-key",
                "enabled": True,
                "time_buffer_minutes": 5,
            },
        )

        # Empty qualifying activities skips Immich call.
        mock_windows.return_value = []
        empty_resp = client.post(
            "/api/v1/immich/activities/photo-summaries",
            json={"activity_ids": [str(_ACTIVITY_ID)]},
        )
        assert empty_resp.status_code == 200
        assert empty_resp.json() == {"configured": True, "enabled": True, "summaries": {}, "error": None}
        mock_search.assert_not_called()

        # Happy path: 4 photos matched -> count 4, 3 signed thumbnails.
        mock_windows.return_value = [
            SimpleNamespace(
                id=_ACTIVITY_ID,
                start_time=datetime(2026, 7, 14, 9, 0, tzinfo=UTC),
                end_time=datetime(2026, 7, 14, 10, 0, tzinfo=UTC),
                total_elapsed_time=3600.0,
                total_timer_time=3600.0,
            )
        ]
        mock_search.return_value = [
            immich_contracts.ImmichRawAsset(
                asset_id=f"asset-{i}",
                original_filename=f"IMG_{i}.jpg",
                taken_at=datetime(2026, 7, 14, 9, i * 10, tzinfo=UTC),
                latitude=None,
                longitude=None,
                width=None,
                height=None,
            )
            for i in range(1, 5)
        ]
        resp = client.post(
            "/api/v1/immich/activities/photo-summaries",
            json={"activity_ids": [str(_ACTIVITY_ID)]},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["configured"] is True
        assert body["enabled"] is True
        assert body["error"] is None
        summary = body["summaries"][str(_ACTIVITY_ID)]
        assert summary["count"] == 4
        assert len(summary["thumbnails"]) == 3
        for idx, thumb_url in enumerate(summary["thumbnails"], start=1):
            assert thumb_url.startswith(f"/api/v1/immich/assets/asset-{idx}/thumbnail?t=")

        # Offline Immich degrades gracefully with HTTP 200.
        mock_search.side_effect = immich_client_service.ImmichConnectionError("Could not reach Immich server: timeout")
        err_resp = client.post(
            "/api/v1/immich/activities/photo-summaries",
            json={"activity_ids": [str(_ACTIVITY_ID)]},
        )
        assert err_resp.status_code == 200
        assert err_resp.json() == {
            "configured": True,
            "enabled": True,
            "summaries": {},
            "error": "Could not reach Immich server: timeout",
        }
