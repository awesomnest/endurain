"""HTTP client for a user's self-hosted Immich server API.

Private LAN and Tailscale IP addresses are intentionally permitted because
Immich runs on the user's self-hosted server or NAS.
"""

from datetime import UTC, datetime
from typing import Any

import requests

import core.exceptions as core_exceptions
import core.logger as core_logger
import modules.immich.constants as immich_constants
import modules.immich.contracts as immich_contracts

logger = core_logger.get_logger(__name__)


class ImmichClientError(Exception):
    """Base error raised when an Immich server request fails with a caller-safe message."""


class ImmichAuthError(ImmichClientError):
    """Raised when Immich rejects the supplied API key (HTTP 401 or 403)."""


class ImmichNotFoundError(ImmichClientError):
    """Raised when the requested Immich asset does not exist (HTTP 404)."""


class ImmichConnectionError(ImmichClientError):
    """Raised when the Immich server cannot be reached or times out."""


class ImmichUpstreamError(ImmichClientError):
    """Raised when Immich returns an unexpected status or malformed payload."""


def _headers(api_key: str, *, accept: str = "application/json") -> dict[str, str]:
    """Build standard Immich request headers carrying the ``x-api-key`` header."""
    return {
        "x-api-key": api_key,
        "Accept": accept,
    }


def _format_utc_iso(dt: datetime) -> str:
    """Format a datetime as an ISO-8601 UTC string ending in ``Z`` for Immich metadata search."""
    aware = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return aware.isoformat().replace("+00:00", "Z")


def _parse_iso_datetime(value: object) -> datetime | None:
    """Parse an ISO-8601 timestamp from Immich into a timezone-aware UTC datetime."""
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _as_optional_float(value: object) -> float | None:
    """Convert a JSON numeric value to float when valid, ignoring booleans."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def _as_optional_int(value: object) -> int | None:
    """Convert a JSON integer value to int when valid, ignoring booleans."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _sanitize_image_content_type(raw_header: str | None) -> str:
    """Sanitize a response Content-Type header against the allow-listed image MIME types."""
    if not raw_header:
        return immich_constants.DEFAULT_PROXY_IMAGE_MEDIA_TYPE
    media_type = raw_header.split(";", 1)[0].strip().lower()
    if media_type in immich_constants.ALLOWED_PROXY_IMAGE_MEDIA_TYPES:
        return media_type
    return immich_constants.DEFAULT_PROXY_IMAGE_MEDIA_TYPE


def _raise_for_immich_status(response: requests.Response, *, context: str) -> None:
    """Translate non-2xx Immich HTTP statuses into typed client errors."""
    code = response.status_code
    if 200 <= code < 300:
        return
    if code in {401, 403}:
        raise ImmichAuthError(f"Invalid Immich API key (HTTP {code})")
    if code == 404:
        raise ImmichNotFoundError("Immich asset not found")
    logger.debug(
        "Immich server returned unexpected HTTP status",
        extra=core_logger.context(context=context, status_code=code),
    )
    raise ImmichUpstreamError(f"Immich server returned HTTP {code}")


def get_current_user(server_url: str, api_key: str) -> immich_contracts.ImmichUserInfo:
    """Validate credentials against Immich ``GET /api/users/me``.

    Args:
        server_url: Normalized Immich base URL (no trailing slash).
        api_key: Plaintext Immich API key.

    Returns:
        The authenticated Immich user's name and email.

    Raises:
        ImmichAuthError: On HTTP 401/403.
        ImmichConnectionError: On network/timeout error.
        ImmichUpstreamError: On non-2xx status or non-JSON body.
    """
    url = f"{server_url}/api/users/me"
    try:
        response = requests.get(
            url,
            headers=_headers(api_key),
            timeout=immich_constants.TEST_REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException as err:
        raise ImmichConnectionError(f"Could not reach Immich server: {err}") from err

    _raise_for_immich_status(response, context="users/me")
    try:
        payload = response.json()
    except ValueError as err:
        raise ImmichUpstreamError("Immich server returned an invalid JSON response") from err

    if not isinstance(payload, dict):
        raise ImmichUpstreamError("Immich server returned an unexpected user payload")

    name_raw = payload.get("name")
    name = name_raw.strip() if isinstance(name_raw, str) and name_raw.strip() else None
    if name is None:
        parts = [
            p.strip() for p in (payload.get("firstName"), payload.get("lastName")) if isinstance(p, str) and p.strip()
        ]
        name = " ".join(parts) if parts else None

    email_raw = payload.get("email")
    email = email_raw.strip() if isinstance(email_raw, str) and email_raw.strip() else None
    return immich_contracts.ImmichUserInfo(name=name, email=email)


def search_photos_by_time_range(
    server_url: str,
    api_key: str,
    taken_after: datetime,
    taken_before: datetime,
    *,
    size: int = immich_constants.SEARCH_PAGE_SIZE,
) -> list[immich_contracts.ImmichRawAsset]:
    """Query Immich ``POST /api/search/metadata`` for images taken within ``[taken_after, taken_before]``.

    Args:
        server_url: Normalized Immich base URL (no trailing slash).
        api_key: Plaintext Immich API key.
        taken_after: Inclusive lower UTC timestamp bound.
        taken_before: Inclusive upper UTC timestamp bound.
        size: Maximum number of image assets to request from Immich.

    Returns:
        Chronologically ordered list of matched image assets.

    Raises:
        ImmichAuthError: On HTTP 401/403.
        ImmichConnectionError: On network/timeout error.
        ImmichUpstreamError: On non-2xx status or malformed payload.
    """
    url = f"{server_url}/api/search/metadata"
    body = {
        "takenAfter": _format_utc_iso(taken_after),
        "takenBefore": _format_utc_iso(taken_before),
        "type": "IMAGE",
        "size": size,
    }
    try:
        response = requests.post(
            url,
            headers=_headers(api_key),
            json=body,
            timeout=immich_constants.API_REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException as err:
        raise ImmichConnectionError(f"Could not reach Immich server: {err}") from err

    _raise_for_immich_status(response, context="search/metadata")
    try:
        payload = response.json()
    except ValueError as err:
        raise ImmichUpstreamError("Immich server returned an invalid search response") from err

    assets_container = payload.get("assets") if isinstance(payload, dict) else None
    raw_items = assets_container.get("items") if isinstance(assets_container, dict) else None
    if not isinstance(raw_items, list):
        return []

    parsed: list[immich_contracts.ImmichRawAsset] = []
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        raw_id = entry.get("id")
        if not isinstance(raw_id, str) or not raw_id.strip():
            continue
        raw_exif = entry.get("exifInfo")
        exif: dict[str, Any] = raw_exif if isinstance(raw_exif, dict) else {}
        taken_at = (
            _parse_iso_datetime(exif.get("dateTimeOriginal"))
            or _parse_iso_datetime(entry.get("fileCreatedAt"))
            or _parse_iso_datetime(entry.get("localDateTime"))
        )
        original_filename = entry.get("originalFileName")
        parsed.append(
            immich_contracts.ImmichRawAsset(
                asset_id=raw_id.strip(),
                original_filename=original_filename if isinstance(original_filename, str) else None,
                taken_at=taken_at,
                latitude=_as_optional_float(exif.get("latitude")),
                longitude=_as_optional_float(exif.get("longitude")),
                width=_as_optional_int(exif.get("exifImageWidth")),
                height=_as_optional_int(exif.get("exifImageHeight")),
            )
        )

    sentinel = datetime.max.replace(tzinfo=UTC)
    parsed.sort(key=lambda item: (item.taken_at is None, item.taken_at or sentinel, item.asset_id))
    return parsed


def fetch_asset_info(server_url: str, api_key: str, asset_id: str) -> dict[str, Any]:
    """Fetch metadata for a single Immich asset via ``GET /api/assets/{asset_id}``.

    Args:
        server_url: Normalized Immich base URL (no trailing slash).
        api_key: Plaintext Immich API key.
        asset_id: Immich asset identifier.

    Returns:
        Decoded JSON metadata dictionary.

    Raises:
        ImmichAuthError: On HTTP 401/403.
        ImmichNotFoundError: On HTTP 404.
        ImmichConnectionError: On network/timeout error.
        ImmichUpstreamError: On non-2xx status or non-JSON payload.
    """
    url = f"{server_url}/api/assets/{asset_id}"
    try:
        response = requests.get(
            url,
            headers=_headers(api_key),
            timeout=immich_constants.API_REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException as err:
        raise ImmichConnectionError(f"Could not reach Immich server: {err}") from err

    _raise_for_immich_status(response, context="assets/info")
    try:
        payload = response.json()
    except ValueError as err:
        raise ImmichUpstreamError("Immich server returned an invalid asset metadata response") from err
    if not isinstance(payload, dict):
        raise ImmichUpstreamError("Immich server returned an unexpected asset metadata payload")
    return payload


def download_asset_bytes(
    server_url: str,
    api_key: str,
    asset_id: str,
    variant: str,
    *,
    max_bytes: int | None = None,
) -> tuple[bytes, str]:
    """Download an Immich asset thumbnail or original image, optionally enforcing a byte cap.

    Args:
        server_url: Normalized Immich base URL (no trailing slash).
        api_key: Plaintext Immich API key.
        asset_id: Immich asset identifier.
        variant: ``"thumbnail"`` (``?size=preview``) or ``"original"``.
        max_bytes: Optional maximum response size in bytes; raises ``PayloadTooLargeError`` if exceeded.

    Returns:
        Tuple of ``(image_bytes, sanitized_media_type)``.

    Raises:
        ValueError: When ``variant`` is not recognized.
        PayloadTooLargeError: When the downloaded payload exceeds ``max_bytes``.
        ImmichAuthError: On HTTP 401/403.
        ImmichNotFoundError: On HTTP 404.
        ImmichConnectionError: On network/timeout error.
        ImmichUpstreamError: On non-2xx status.
    """
    if variant == immich_constants.VARIANT_THUMBNAIL:
        url = f"{server_url}/api/assets/{asset_id}/thumbnail"
        params: dict[str, str] | None = {"size": "preview"}
    elif variant == immich_constants.VARIANT_ORIGINAL:
        url = f"{server_url}/api/assets/{asset_id}/original"
        params = None
    else:
        raise ValueError(f"Unsupported Immich asset variant: {variant}")

    try:
        response = requests.get(
            url,
            headers=_headers(api_key, accept="image/*,*/*;q=0.8"),
            params=params,
            timeout=immich_constants.ASSET_DOWNLOAD_TIMEOUT_SECONDS,
            stream=True,
        )
    except requests.RequestException as err:
        raise ImmichConnectionError(f"Could not reach Immich server: {err}") from err

    with response:
        _raise_for_immich_status(response, context=f"assets/{variant}")
        if max_bytes is not None:
            raw_len = response.headers.get("Content-Length")
            if raw_len is not None:
                try:
                    if int(raw_len) > max_bytes:
                        raise core_exceptions.PayloadTooLargeError("Immich photo exceeds maximum allowed image size")
                except ValueError:
                    pass

        chunks: list[bytes] = []
        total = 0
        try:
            for chunk in response.iter_content(chunk_size=immich_constants.DOWNLOAD_CHUNK_SIZE_BYTES):
                if not chunk:
                    continue
                total += len(chunk)
                if max_bytes is not None and total > max_bytes:
                    raise core_exceptions.PayloadTooLargeError("Immich photo exceeds maximum allowed image size")
                chunks.append(chunk)
        except requests.RequestException as err:
            raise ImmichConnectionError(f"Error downloading image from Immich server: {err}") from err

        content_type = _sanitize_image_content_type(response.headers.get("Content-Type"))
        return b"".join(chunks), content_type
