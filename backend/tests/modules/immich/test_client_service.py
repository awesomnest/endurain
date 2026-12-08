"""Unit tests for the Immich HTTP client (modules.immich.client_service)."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
import requests

import core.exceptions as core_exceptions
import modules.immich.client_service as immich_client_service
import modules.immich.constants as immich_constants


def _mock_response(
    *,
    status_code: int = 200,
    json_data: object = None,
    headers: dict[str, str] | None = None,
    chunks: list[bytes] | None = None,
) -> MagicMock:
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.headers = headers or {}
    resp.json.return_value = json_data
    resp.iter_content.return_value = iter(chunks or [])
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class TestGetCurrentUser:
    @patch("modules.immich.client_service.requests.get")
    def test_returns_user_info_on_200(self, mock_get: MagicMock) -> None:
        mock_get.return_value = _mock_response(
            status_code=200,
            json_data={"name": "Tadej", "email": "tadej@example.com"},
        )
        info = immich_client_service.get_current_user("http://192.168.1.50:2283", "secret-key")

        assert info.name == "Tadej"
        assert info.email == "tadej@example.com"
        mock_get.assert_called_once_with(
            "http://192.168.1.50:2283/api/users/me",
            headers={"x-api-key": "secret-key", "Accept": "application/json"},
            timeout=immich_constants.TEST_REQUEST_TIMEOUT_SECONDS,
        )

    @patch("modules.immich.client_service.requests.get")
    def test_raises_auth_error_on_401(self, mock_get: MagicMock) -> None:
        mock_get.return_value = _mock_response(status_code=401)
        with pytest.raises(immich_client_service.ImmichAuthError, match="HTTP 401"):
            immich_client_service.get_current_user("http://192.168.1.50:2283", "bad-key")

    @patch("modules.immich.client_service.requests.get")
    def test_raises_connection_error_on_network_failure(self, mock_get: MagicMock) -> None:
        mock_get.side_effect = requests.ConnectionError("Connection refused")
        with pytest.raises(immich_client_service.ImmichConnectionError, match="Could not reach Immich server"):
            immich_client_service.get_current_user("http://192.168.1.50:2283", "key")


class TestSearchPhotosByTimeRange:
    @patch("modules.immich.client_service.requests.post")
    def test_parses_and_sorts_assets_chronologically(self, mock_post: MagicMock) -> None:
        mock_post.return_value = _mock_response(
            status_code=200,
            json_data={
                "assets": {
                    "items": [
                        {
                            "id": "asset-late",
                            "originalFileName": "IMG_2.jpg",
                            "fileCreatedAt": "2026-07-14T09:45:00Z",
                            "exifInfo": {
                                "dateTimeOriginal": "2026-07-14T09:45:00Z",
                                "latitude": 46.06,
                                "longitude": 14.51,
                                "exifImageWidth": 4032,
                                "exifImageHeight": 3024,
                            },
                        },
                        {
                            "id": "asset-early",
                            "originalFileName": "IMG_1.jpg",
                            "fileCreatedAt": "2026-07-14T09:12:00Z",
                            "exifInfo": {
                                "dateTimeOriginal": "2026-07-14T09:12:00Z",
                            },
                        },
                    ]
                }
            },
        )
        start = datetime(2026, 7, 14, 9, 0, tzinfo=UTC)
        end = datetime(2026, 7, 14, 10, 0, tzinfo=UTC)
        assets = immich_client_service.search_photos_by_time_range(
            "http://192.168.1.50:2283",
            "api-key",
            start,
            end,
        )

        assert [a.asset_id for a in assets] == ["asset-early", "asset-late"]
        assert assets[1].latitude == 46.06
        assert assets[1].longitude == 14.51
        assert assets[1].width == 4032
        assert assets[1].height == 3024
        mock_post.assert_called_once_with(
            "http://192.168.1.50:2283/api/search/metadata",
            headers={"x-api-key": "api-key", "Accept": "application/json"},
            json={
                "takenAfter": "2026-07-14T09:00:00Z",
                "takenBefore": "2026-07-14T10:00:00Z",
                "type": "IMAGE",
                "size": 50,
            },
            timeout=immich_constants.API_REQUEST_TIMEOUT_SECONDS,
        )

    @patch("modules.immich.client_service.requests.post")
    def test_custom_size_passed_to_immich(self, mock_post: MagicMock) -> None:
        mock_post.return_value = _mock_response(status_code=200, json_data={"assets": {"items": []}})
        start = datetime(2026, 7, 1, 8, 0, tzinfo=UTC)
        end = datetime(2026, 7, 14, 10, 0, tzinfo=UTC)
        assets = immich_client_service.search_photos_by_time_range(
            "http://192.168.1.50:2283",
            "api-key",
            start,
            end,
            size=250,
        )
        assert assets == []
        assert mock_post.call_args.kwargs["json"]["size"] == 250
        assert mock_post.call_args.kwargs["json"]["type"] == "IMAGE"

    @patch("modules.immich.client_service.requests.post")
    def test_prefers_utc_file_created_at_over_local_date_time(self, mock_post: MagicMock) -> None:
        mock_post.return_value = _mock_response(
            status_code=200,
            json_data={
                "assets": {
                    "items": [
                        {
                            "id": "asset-no-exif-dt",
                            "originalFileName": "IMG_NO_EXIF.jpg",
                            "fileCreatedAt": "2026-07-14T09:15:00Z",
                            "localDateTime": "2026-07-14T11:15:00Z",
                            "exifInfo": {},
                        }
                    ]
                }
            },
        )
        start = datetime(2026, 7, 14, 9, 0, tzinfo=UTC)
        end = datetime(2026, 7, 14, 10, 0, tzinfo=UTC)
        assets = immich_client_service.search_photos_by_time_range(
            "http://192.168.1.50:2283",
            "api-key",
            start,
            end,
        )
        assert len(assets) == 1
        assert assets[0].taken_at == datetime(2026, 7, 14, 9, 15, tzinfo=UTC)


class TestDownloadAssetBytes:
    @patch("modules.immich.client_service.requests.get")
    def test_thumbnail_uses_preview_size_and_sanitizes_content_type(self, mock_get: MagicMock) -> None:
        mock_get.return_value = _mock_response(
            status_code=200,
            headers={"Content-Type": "text/html; charset=utf-8"},
            chunks=[b"jpeg-bytes"],
        )
        data, content_type = immich_client_service.download_asset_bytes(
            "http://192.168.1.50:2283",
            "api-key",
            "asset-1",
            immich_constants.VARIANT_THUMBNAIL,
        )
        assert data == b"jpeg-bytes"
        # Non-image Content-Type is sanitized to safe image/jpeg fallback.
        assert content_type == "image/jpeg"
        assert mock_get.call_args.kwargs["params"] == {"size": "preview"}

    @patch("modules.immich.client_service.requests.get")
    def test_enforces_max_bytes_limit(self, mock_get: MagicMock) -> None:
        mock_get.return_value = _mock_response(
            status_code=200,
            headers={"Content-Type": "image/jpeg"},
            chunks=[b"a" * 60, b"b" * 60],
        )
        with pytest.raises(core_exceptions.PayloadTooLargeError):
            immich_client_service.download_asset_bytes(
                "http://192.168.1.50:2283",
                "api-key",
                "asset-1",
                immich_constants.VARIANT_ORIGINAL,
                max_bytes=100,
            )
