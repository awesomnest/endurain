"""Unit tests for the Wahoo Cloud API HTTP client service."""

from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest
import requests

import core.exceptions as core_exceptions
import modules.wahoo.client_service as wahoo_client_service
import modules.wahoo.constants as wahoo_constants


def _make_response(
    status_code: int = 200,
    json_body: dict | None = None,
    headers: dict[str, str] | None = None,
    chunks: list[bytes] | None = None,
) -> MagicMock:
    response = MagicMock(spec=requests.Response)
    response.status_code = status_code
    response.headers = headers or {}
    if json_body is not None:
        response.json.return_value = json_body
    else:
        response.json.side_effect = ValueError("No JSON")
    response.iter_content.return_value = iter(chunks or [])
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


class TestBuildAuthorizeUrl:
    def test_builds_wahoo_authorize_url_with_required_scopes(self):
        url = wahoo_client_service.build_authorize_url(
            client_id="wahoo-client-123",
            redirect_uri="https://endurain.example.com/wahoo/callback",
            state="opaque-state-value-12345678901234567890",
        )
        parsed = urlparse(url)
        params = parse_qs(parsed.query)

        assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == "https://api.wahooligan.com/oauth/authorize"
        assert params["client_id"] == ["wahoo-client-123"]
        assert params["redirect_uri"] == ["https://endurain.example.com/wahoo/callback"]
        assert params["response_type"] == ["code"]
        assert params["scope"] == ["user_read workouts_read offline_data"]
        assert params["state"] == ["opaque-state-value-12345678901234567890"]


class TestExchangeAndRefreshTokens:
    def test_exchange_code_posts_form_with_timeout_and_parses_tokens(self):
        mock_resp = _make_response(
            200,
            {
                "access_token": "acc-123",
                "refresh_token": "ref-456",
                "expires_in": 7200,
                "token_type": "Bearer",
                "scope": "user_read workouts_read offline_data",
            },
        )
        with patch.object(wahoo_client_service.requests, "post", return_value=mock_resp) as post_mock:
            tokens = wahoo_client_service.exchange_code("cid", "csec", "auth-code", "https://app.example/cb")

        assert tokens.access_token == "acc-123"
        assert tokens.refresh_token == "ref-456"
        assert tokens.token_type == "Bearer"
        assert tokens.expires_at > datetime.now(UTC) + timedelta(seconds=7100)
        assert post_mock.call_args.args[0] == "https://api.wahooligan.com/oauth/token"
        assert post_mock.call_args.kwargs["timeout"] == wahoo_constants.HTTP_TIMEOUT_SECONDS
        assert post_mock.call_args.kwargs["data"]["grant_type"] == "authorization_code"

    def test_refresh_access_token_posts_refresh_grant(self):
        mock_resp = _make_response(
            200,
            {"access_token": "new-acc", "refresh_token": "new-ref", "expires_in": 3600},
        )
        with patch.object(wahoo_client_service.requests, "post", return_value=mock_resp) as post_mock:
            tokens = wahoo_client_service.refresh_access_token("cid", "csec", "old-ref")

        assert tokens.access_token == "new-acc"
        assert tokens.refresh_token == "new-ref"
        assert post_mock.call_args.kwargs["data"]["grant_type"] == "refresh_token"
        assert post_mock.call_args.kwargs["data"]["refresh_token"] == "old-ref"
        assert post_mock.call_args.kwargs["timeout"] == wahoo_constants.HTTP_TIMEOUT_SECONDS

    def test_refresh_401_raises_token_revoked_error(self):
        mock_resp = _make_response(401, {"error": "unauthorized"})
        with (
            patch.object(wahoo_client_service.requests, "post", return_value=mock_resp),
            pytest.raises(wahoo_client_service.WahooTokenRevokedError),
        ):
            wahoo_client_service.refresh_access_token("cid", "csec", "bad-ref")

    def test_refresh_400_invalid_grant_raises_token_revoked_error(self):
        mock_resp = _make_response(400, {"error": "invalid_grant"})
        with (
            patch.object(wahoo_client_service.requests, "post", return_value=mock_resp),
            pytest.raises(wahoo_client_service.WahooTokenRevokedError),
        ):
            wahoo_client_service.refresh_access_token("cid", "csec", "spent-ref")

    def test_exchange_400_other_error_raises_dependency_failed(self):
        mock_resp = _make_response(400, {"error": "invalid_client"})
        with (
            patch.object(wahoo_client_service.requests, "post", return_value=mock_resp),
            pytest.raises(core_exceptions.DependencyFailedError),
        ):
            wahoo_client_service.exchange_code("cid", "csec", "code", "https://app.example/cb")

    def test_exchange_network_error_raises_upstream_error(self):
        with (
            patch.object(
                wahoo_client_service.requests,
                "post",
                side_effect=requests.Timeout("timed out"),
            ),
            pytest.raises(core_exceptions.UpstreamError),
        ):
            wahoo_client_service.exchange_code("cid", "csec", "code", "https://app.example/cb")

    def test_exchange_missing_access_token_raises_upstream_error(self):
        mock_resp = _make_response(200, {"token_type": "Bearer"})
        with (
            patch.object(wahoo_client_service.requests, "post", return_value=mock_resp),
            pytest.raises(core_exceptions.UpstreamError),
        ):
            wahoo_client_service.exchange_code("cid", "csec", "code", "https://app.example/cb")


class TestRateLimitAndApiCalls:
    def test_429_with_integer_retry_after_sets_retry_at(self):
        before = datetime.now(UTC)
        mock_resp = _make_response(429, headers={"Retry-After": "120"})
        with (
            patch.object(wahoo_client_service.requests, "get", return_value=mock_resp),
            pytest.raises(core_exceptions.TooManyRequestsError) as exc_info,
        ):
            wahoo_client_service.list_workouts("acc", page=1, per_page=30)

        assert exc_info.value.scope is core_exceptions.TooManyRequestsScope.PROVIDER
        assert exc_info.value.retry_at is not None
        assert exc_info.value.retry_at >= before + timedelta(seconds=115)

    def test_429_with_http_date_retry_after_sets_retry_at(self):
        target = (datetime.now(UTC) + timedelta(minutes=5)).replace(microsecond=0)
        mock_resp = _make_response(429, headers={"Retry-After": format_datetime(target, usegmt=True)})
        with (
            patch.object(wahoo_client_service.requests, "get", return_value=mock_resp),
            pytest.raises(core_exceptions.TooManyRequestsError) as exc_info,
        ):
            wahoo_client_service.get_authenticated_user("acc")

        assert exc_info.value.retry_at == target

    def test_429_without_retry_after_uses_default_backoff(self):
        before = datetime.now(UTC)
        mock_resp = _make_response(429)
        with (
            patch.object(wahoo_client_service.requests, "get", return_value=mock_resp),
            pytest.raises(core_exceptions.TooManyRequestsError) as exc_info,
        ):
            wahoo_client_service.list_workouts("acc")

        assert exc_info.value.retry_at is not None
        expected_min = before + timedelta(seconds=wahoo_constants.DEFAULT_RATE_LIMIT_RETRY_SECONDS - 2)
        assert exc_info.value.retry_at >= expected_min

    def test_get_authenticated_user_returns_string_id(self):
        mock_resp = _make_response(200, {"id": 987654, "email": "rider@example.com"})
        with patch.object(wahoo_client_service.requests, "get", return_value=mock_resp) as get_mock:
            profile = wahoo_client_service.get_authenticated_user("acc-token")

        assert profile.wahoo_user_id == "987654"
        assert get_mock.call_args.kwargs["headers"] == {"Authorization": "Bearer acc-token"}
        assert get_mock.call_args.kwargs["timeout"] == wahoo_constants.HTTP_TIMEOUT_SECONDS

    def test_list_workouts_returns_page_metadata(self):
        mock_resp = _make_response(
            200,
            {
                "workouts": [{"id": 1, "name": "Ride"}],
                "total": 45,
                "page": 2,
                "per_page": 20,
            },
        )
        with patch.object(wahoo_client_service.requests, "get", return_value=mock_resp) as get_mock:
            page = wahoo_client_service.list_workouts("acc-token", page=2, per_page=20)

        assert page.workouts == [{"id": 1, "name": "Ride"}]
        assert page.total == 45
        assert page.page == 2
        assert page.per_page == 20
        assert get_mock.call_args.kwargs["params"] == {"page": 2, "per_page": 20}

    def test_500_raises_upstream_error(self):
        mock_resp = _make_response(503)
        with (
            patch.object(wahoo_client_service.requests, "get", return_value=mock_resp),
            pytest.raises(core_exceptions.UpstreamError),
        ):
            wahoo_client_service.list_workouts("acc-token")

    def test_revoke_permissions_sends_delete_with_bearer_and_timeout(self):
        mock_resp = _make_response(204)
        with patch.object(wahoo_client_service.requests, "delete", return_value=mock_resp) as delete_mock:
            wahoo_client_service.revoke_permissions("acc-token")

        assert delete_mock.call_args.args[0] == "https://api.wahooligan.com/v1/permissions"
        assert delete_mock.call_args.kwargs["headers"] == {"Authorization": "Bearer acc-token"}
        assert delete_mock.call_args.kwargs["timeout"] == wahoo_constants.HTTP_TIMEOUT_SECONDS


class TestDownloadFitFile:
    def test_downloads_valid_https_fit_file(self):
        mock_resp = _make_response(200, chunks=[b"chunk1-", b"chunk2"])
        with patch.object(wahoo_client_service.requests, "get", return_value=mock_resp) as get_mock:
            data = wahoo_client_service.download_fit_file("https://cdn.wahooligan.com/files/workout.fit")

        assert data == b"chunk1-chunk2"
        assert get_mock.call_args.kwargs["timeout"] == wahoo_constants.DOWNLOAD_TIMEOUT_SECONDS
        assert get_mock.call_args.kwargs["stream"] is True

    @pytest.mark.parametrize(
        "bad_url",
        [
            "http://cdn.wahooligan.com/workout.fit",
            "ftp://cdn.wahooligan.com/workout.fit",
            "https://localhost/workout.fit",
            "https://127.0.0.1/workout.fit",
            "https://10.0.0.5/workout.fit",
            "https://169.254.169.254/latest/meta-data",
            "not-a-url",
        ],
    )
    def test_rejects_non_https_or_private_urls(self, bad_url: str):
        with (
            patch.object(wahoo_client_service.requests, "get") as get_mock,
            pytest.raises(core_exceptions.InvalidInputError),
        ):
            wahoo_client_service.download_fit_file(bad_url)
        get_mock.assert_not_called()

    def test_enforces_max_fit_file_size(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(wahoo_constants, "MAX_FIT_FILE_BYTES", 10)
        mock_resp = _make_response(200, chunks=[b"123456", b"78901"])
        with (
            patch.object(wahoo_client_service.requests, "get", return_value=mock_resp),
            pytest.raises(core_exceptions.PayloadTooLargeError),
        ):
            wahoo_client_service.download_fit_file("https://cdn.wahooligan.com/files/huge.fit")
