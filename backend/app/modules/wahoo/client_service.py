"""Wahoo Cloud API v1 HTTP client: OAuth token exchange, user/workout reads, and FIT downloads."""

import ipaddress
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlencode, urlparse

import requests

import core.exceptions as core_exceptions
import core.logger as core_logger
import modules.wahoo.constants as wahoo_constants
import modules.wahoo.contracts as wahoo_contracts

logger = core_logger.get_logger(__name__)


class WahooTokenRevokedError(core_exceptions.DependencyFailedError):
    """Raised when Wahoo rejects an access or refresh token (401 or revoked grant)."""


def _parse_retry_after(header_value: str | None) -> datetime:
    """Compute when a Wahoo rate limit clears from a ``Retry-After`` header.

    Args:
        header_value: Raw ``Retry-After`` header value, or ``None``.

    Returns:
        UTC timestamp after which the request may be retried.
    """
    now = datetime.now(UTC)
    if header_value:
        stripped = header_value.strip()
        try:
            seconds = max(0, int(stripped))
            return now + timedelta(seconds=seconds)
        except ValueError:
            pass
        try:
            parsed = parsedate_to_datetime(stripped)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            return max(now, parsed.astimezone(UTC))
        except (TypeError, ValueError):
            pass
    return now + timedelta(seconds=wahoo_constants.DEFAULT_RATE_LIMIT_RETRY_SECONDS)


def _json_body_or_empty(response: requests.Response) -> dict[str, Any]:
    """Decode a JSON object response body, returning an empty dict if unreadable."""
    try:
        payload = response.json()
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _raise_for_wahoo_response(
    response: requests.Response,
    *,
    context: str,
    token_endpoint: bool = False,
) -> None:
    """Translate non-2xx Wahoo HTTP responses into domain errors.

    Args:
        response: The HTTP response from Wahoo.
        context: Short label naming the operation, for diagnostics.
        token_endpoint: Whether the response came from ``POST /oauth/token``.

    Raises:
        TooManyRequestsError: When Wahoo responds with HTTP 429.
        WahooTokenRevokedError: When Wahoo responds with HTTP 401 or refuses a refresh grant.
        DependencyFailedError: When Wahoo responds with another 4xx status.
        UpstreamError: When Wahoo responds with a 5xx status.
    """
    status_code = response.status_code
    if 200 <= status_code < 300:
        return

    if status_code == 429:
        retry_at = _parse_retry_after(response.headers.get("Retry-After"))
        raise core_exceptions.TooManyRequestsError(
            "Wahoo API rate limit exceeded. Please try again later.",
            scope=core_exceptions.TooManyRequestsScope.PROVIDER,
            retry_at=retry_at,
        )

    if status_code == 401:
        raise WahooTokenRevokedError("Wahoo rejected the access token. Please reconnect your Wahoo account.")

    if token_endpoint and status_code == 400:
        body = _json_body_or_empty(response)
        if body.get("error") == "invalid_grant":
            raise WahooTokenRevokedError("Wahoo refused the OAuth grant. Please reconnect your Wahoo account.")
        raise core_exceptions.DependencyFailedError("Wahoo rejected the OAuth token request.")

    if 400 <= status_code < 500:
        raise core_exceptions.DependencyFailedError(f"Wahoo API rejected the {context} request.")

    logger.debug(
        "Wahoo API returned server error",
        extra=core_logger.context(context=context, status_code=status_code),
    )
    raise core_exceptions.UpstreamError("Wahoo API is temporarily unavailable.")


def _parse_token_payload(payload: dict[str, Any]) -> wahoo_contracts.WahooTokenPayload:
    """Validate and convert a Wahoo ``/oauth/token`` JSON response.

    Args:
        payload: Parsed JSON body from Wahoo.

    Returns:
        Typed token payload with UTC expiration timestamp.

    Raises:
        UpstreamError: When required token fields are missing or invalid.
    """
    access_token = payload.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise core_exceptions.UpstreamError("Wahoo token response did not include an access_token.")

    raw_refresh = payload.get("refresh_token")
    refresh_token = raw_refresh if isinstance(raw_refresh, str) and raw_refresh else None

    raw_expires_in = payload.get("expires_in")
    if isinstance(raw_expires_in, (int, float)) and raw_expires_in > 0:
        expires_in_seconds = int(raw_expires_in)
    else:
        expires_in_seconds = 7200

    expires_at = datetime.now(UTC) + timedelta(seconds=expires_in_seconds)
    token_type = payload.get("token_type") if isinstance(payload.get("token_type"), str) else None
    scope = payload.get("scope") if isinstance(payload.get("scope"), str) else None
    return wahoo_contracts.WahooTokenPayload(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=expires_at,
        token_type=token_type,
        scope=scope,
    )


def build_authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    """Build the Wahoo OAuth 2.0 authorization URL.

    Args:
        client_id: Wahoo API application client ID.
        redirect_uri: OAuth callback URL registered with Wahoo.
        state: One-time CSRF state token.

    Returns:
        Full authorization URL requesting ``user_read workouts_read offline_data``.
    """
    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": wahoo_constants.OAUTH_SCOPE_STRING,
            "state": state,
        }
    )
    return f"{wahoo_constants.API_BASE_URL}{wahoo_constants.AUTHORIZE_PATH}?{params}"


def exchange_code(
    client_id: str,
    client_secret: str,
    code: str,
    redirect_uri: str,
) -> wahoo_contracts.WahooTokenPayload:
    """Exchange a Wahoo OAuth authorization code for access and refresh tokens.

    Args:
        client_id: Wahoo API application client ID.
        client_secret: Wahoo API application client secret.
        code: Authorization code received on the OAuth callback.
        redirect_uri: Redirect URI matching the authorization request.

    Returns:
        The newly issued tokens and expiry.

    Raises:
        TooManyRequestsError: When Wahoo rate limits the request.
        WahooTokenRevokedError: When Wahoo rejects the grant.
        DependencyFailedError: When Wahoo rejects the client or parameters.
        UpstreamError: When Wahoo cannot be reached or returns an invalid response.
    """
    url = f"{wahoo_constants.API_BASE_URL}{wahoo_constants.TOKEN_PATH}"
    try:
        response = requests.post(
            url,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=wahoo_constants.HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as err:
        logger.debug("Wahoo token exchange request failed", exc_info=err)
        raise core_exceptions.UpstreamError("Could not reach Wahoo to exchange authorization code.") from err

    _raise_for_wahoo_response(response, context="token exchange", token_endpoint=True)
    return _parse_token_payload(_json_body_or_empty(response))


def refresh_access_token(
    client_id: str,
    client_secret: str,
    refresh_token: str,
) -> wahoo_contracts.WahooTokenPayload:
    """Refresh a Wahoo OAuth access token using a single-use refresh token.

    Args:
        client_id: Wahoo API application client ID.
        client_secret: Wahoo API application client secret.
        refresh_token: Current single-use Wahoo refresh token.

    Returns:
        The rotated access and refresh tokens with expiry.

    Raises:
        TooManyRequestsError: When Wahoo rate limits the request.
        WahooTokenRevokedError: When Wahoo refuses the refresh token.
        DependencyFailedError: When Wahoo rejects the request with another 4xx status.
        UpstreamError: When Wahoo cannot be reached or returns an invalid response.
    """
    url = f"{wahoo_constants.API_BASE_URL}{wahoo_constants.TOKEN_PATH}"
    try:
        response = requests.post(
            url,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=wahoo_constants.HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as err:
        logger.debug("Wahoo token refresh request failed", exc_info=err)
        raise core_exceptions.UpstreamError("Could not reach Wahoo to refresh access token.") from err

    _raise_for_wahoo_response(response, context="token refresh", token_endpoint=True)
    return _parse_token_payload(_json_body_or_empty(response))


def get_authenticated_user(access_token: str) -> wahoo_contracts.WahooUserProfile:
    """Fetch the authenticated athlete's profile from ``GET /v1/user``.

    Args:
        access_token: Valid Wahoo OAuth access token.

    Returns:
        The authenticated Wahoo user profile.

    Raises:
        TooManyRequestsError: When Wahoo rate limits the request.
        WahooTokenRevokedError: When Wahoo answers 401.
        DependencyFailedError: When Wahoo rejects the request with another 4xx status.
        UpstreamError: When Wahoo cannot be reached or omits the user ID.
    """
    url = f"{wahoo_constants.API_BASE_URL}{wahoo_constants.USER_PATH}"
    try:
        response = requests.get(
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=wahoo_constants.HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as err:
        logger.debug("Wahoo user lookup request failed", exc_info=err)
        raise core_exceptions.UpstreamError("Could not reach Wahoo to read user profile.") from err

    _raise_for_wahoo_response(response, context="user profile")
    body = _json_body_or_empty(response)
    raw_id = body.get("id")
    if raw_id is None or str(raw_id) == "":
        raise core_exceptions.UpstreamError("Wahoo user response did not include an id.")
    return wahoo_contracts.WahooUserProfile(wahoo_user_id=str(raw_id))


def list_workouts(
    access_token: str,
    *,
    page: int = 1,
    per_page: int = wahoo_constants.DEFAULT_WORKOUTS_PER_PAGE,
) -> wahoo_contracts.WahooWorkoutPage:
    """Fetch one page of workouts from ``GET /v1/workouts``.

    Args:
        access_token: Valid Wahoo OAuth access token.
        page: 1-indexed page number.
        per_page: Number of workouts per page.

    Returns:
        The page of raw workout objects and pagination metadata.

    Raises:
        TooManyRequestsError: When Wahoo rate limits the request.
        WahooTokenRevokedError: When Wahoo answers 401.
        DependencyFailedError: When Wahoo rejects the request with another 4xx status.
        UpstreamError: When Wahoo cannot be reached or returns a malformed payload.
    """
    url = f"{wahoo_constants.API_BASE_URL}{wahoo_constants.WORKOUTS_PATH}"
    try:
        response = requests.get(
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            params={"page": page, "per_page": per_page},
            timeout=wahoo_constants.HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as err:
        logger.debug("Wahoo workouts list request failed", exc_info=err)
        raise core_exceptions.UpstreamError("Could not reach Wahoo to list workouts.") from err

    _raise_for_wahoo_response(response, context="list workouts")
    body = _json_body_or_empty(response)
    raw_workouts = body.get("workouts")
    if not isinstance(raw_workouts, list):
        raise core_exceptions.UpstreamError("Wahoo workouts response did not contain a workouts list.")

    workouts = [item for item in raw_workouts if isinstance(item, dict)]
    raw_total = body.get("total")
    total = int(raw_total) if isinstance(raw_total, int) and not isinstance(raw_total, bool) else None
    raw_page = body.get("page")
    resolved_page = int(raw_page) if isinstance(raw_page, int) and not isinstance(raw_page, bool) else page
    raw_per_page = body.get("per_page")
    resolved_per_page = (
        int(raw_per_page) if isinstance(raw_per_page, int) and not isinstance(raw_per_page, bool) else per_page
    )
    return wahoo_contracts.WahooWorkoutPage(
        workouts=workouts,
        total=total,
        page=resolved_page,
        per_page=resolved_per_page,
    )


def _validate_https_download_url(file_url: str) -> None:
    """Verify that a workout file download URL is a safe public HTTPS URL.

    Args:
        file_url: Candidate download URL from a Wahoo workout summary.

    Raises:
        InvalidInputError: When the URL is not HTTPS, lacks a host, or targets a local/private address.
    """
    parsed = urlparse(file_url)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise core_exceptions.InvalidInputError("Wahoo FIT download URL must use HTTPS with a valid host.")
    hostname = parsed.hostname.lower()
    if hostname == "localhost" or hostname.endswith(".local"):
        raise core_exceptions.InvalidInputError("Wahoo FIT download URL must not target a local host.")
    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        return
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
        raise core_exceptions.InvalidInputError("Wahoo FIT download URL must not target a private IP address.")


def download_fit_file(file_url: str) -> bytes:
    """Validate and download a Wahoo workout ``.fit`` file over HTTPS.

    Args:
        file_url: Signed HTTPS download URL from ``workout_summary.file.url``.

    Returns:
        Raw FIT file bytes.

    Raises:
        InvalidInputError: When ``file_url`` fails HTTPS/host validation.
        PayloadTooLargeError: When the file exceeds :data:`wahoo_constants.MAX_FIT_FILE_BYTES`.
        TooManyRequestsError: When the upstream host answers 429.
        WahooTokenRevokedError: When the upstream host answers 401.
        DependencyFailedError: When the upstream host answers another 4xx status.
        UpstreamError: When the download fails due to network or 5xx error.
    """
    _validate_https_download_url(file_url)
    try:
        with requests.get(
            file_url,
            timeout=wahoo_constants.DOWNLOAD_TIMEOUT_SECONDS,
            stream=True,
        ) as response:
            _raise_for_wahoo_response(response, context="FIT download")
            chunks: list[bytes] = []
            total_bytes = 0
            for chunk in response.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total_bytes += len(chunk)
                if total_bytes > wahoo_constants.MAX_FIT_FILE_BYTES:
                    raise core_exceptions.PayloadTooLargeError("Wahoo FIT file exceeds maximum allowed size.")
                chunks.append(chunk)
            return b"".join(chunks)
    except requests.RequestException as err:
        logger.debug("Wahoo FIT file download failed", exc_info=err)
        raise core_exceptions.UpstreamError("Could not download Wahoo FIT file.") from err


def revoke_permissions(access_token: str) -> None:
    """Revoke Endurain's Wahoo OAuth permissions via ``DELETE /v1/permissions``.

    Args:
        access_token: Wahoo OAuth access token to revoke.

    Raises:
        TooManyRequestsError: When Wahoo rate limits the request.
        WahooTokenRevokedError: When Wahoo answers 401 (already revoked).
        DependencyFailedError: When Wahoo answers another 4xx status.
        UpstreamError: When Wahoo cannot be reached or returns 5xx.
    """
    url = f"{wahoo_constants.API_BASE_URL}{wahoo_constants.PERMISSIONS_PATH}"
    try:
        response = requests.delete(
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=wahoo_constants.HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as err:
        logger.debug("Wahoo permission revocation request failed", exc_info=err)
        raise core_exceptions.UpstreamError("Could not reach Wahoo to revoke permissions.") from err

    _raise_for_wahoo_response(response, context="revoke permissions")
