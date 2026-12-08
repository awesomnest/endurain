"""Pydantic request and response schemas for the Immich integration routes."""

import uuid
from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

import modules.immich.constants as immich_constants


def _normalize_server_url(value: str) -> str:
    """Validate and normalize an Immich server base URL.

    Allows private LAN and Tailscale IP addresses because Immich is self-hosted
    on the user's home network. Rejects non-HTTP(S) schemes, embedded credentials,
    query strings, fragments, and missing hostnames.

    Args:
        value: Candidate Immich server URL string.

    Returns:
        The normalized URL with surrounding whitespace and trailing slashes removed.

    Raises:
        ValueError: When the URL is malformed or uses a disallowed scheme.
    """
    cleaned = value.strip()
    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise ValueError("server_url must start with http:// or https://")
    if not parsed.hostname:
        raise ValueError("server_url must include a valid hostname or IP address")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("server_url must not include embedded credentials")
    if parsed.query or parsed.fragment:
        raise ValueError("server_url must not include a query string or fragment")
    return cleaned.rstrip("/")


class ImmichConfigRead(BaseModel):
    """Public view of a user's Immich integration configuration (never includes the API key).

    Attributes:
        configured: Whether an Immich connection is stored for the user.
        enabled: Whether automatic activity photo lookup is enabled.
        server_url: Configured Immich base URL, or ``None`` when unconfigured.
        time_buffer_minutes: Window padding before and after an activity, in minutes.
        has_api_key: Whether an encrypted Immich API key is stored.
    """

    configured: bool = Field(..., description="Whether an Immich connection is stored for the user")
    enabled: bool = Field(..., description="Whether automatic Immich photo lookup is enabled")
    server_url: str | None = Field(default=None, description="Configured Immich server base URL")
    time_buffer_minutes: int = Field(
        default=immich_constants.DEFAULT_TIME_BUFFER_MINUTES,
        ge=immich_constants.MIN_TIME_BUFFER_MINUTES,
        le=immich_constants.MAX_TIME_BUFFER_MINUTES,
        description="Time window padding before and after an activity in minutes",
    )
    has_api_key: bool = Field(default=False, description="Whether an Immich API key is stored")


class ImmichConfigUpsert(BaseModel):
    """Payload to create or update a user's Immich configuration.

    Attributes:
        server_url: Base URL of the Immich server (``http://`` or ``https://``).
        api_key: Immich API key (required on first save; optional on update to keep existing key).
        enabled: Whether automatic photo lookup is active.
        time_buffer_minutes: Time window padding before and after an activity (0 to 60 minutes).
    """

    model_config = ConfigDict(extra="forbid")

    server_url: str = Field(min_length=1, max_length=512, description="Base URL of the Immich server")
    api_key: SecretStr | None = Field(
        default=None,
        max_length=512,
        description="Immich API key (required on first save; omit to keep the stored key)",
    )
    enabled: bool = Field(default=True, description="Whether automatic Immich photo lookup is enabled")
    time_buffer_minutes: int = Field(
        default=immich_constants.DEFAULT_TIME_BUFFER_MINUTES,
        ge=immich_constants.MIN_TIME_BUFFER_MINUTES,
        le=immich_constants.MAX_TIME_BUFFER_MINUTES,
        description="Time window padding before and after an activity in minutes",
    )

    @field_validator("server_url")
    @classmethod
    def _check_server_url(cls, value: str) -> str:
        return _normalize_server_url(value)

    @field_validator("api_key", mode="before")
    @classmethod
    def _clean_api_key(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value


class ImmichTestRequest(BaseModel):
    """Optional override credentials for testing Immich connectivity.

    Attributes:
        server_url: Optional Immich server URL; falls back to the stored URL when omitted.
        api_key: Optional Immich API key; falls back to the stored key when omitted.
    """

    model_config = ConfigDict(extra="forbid")

    server_url: str | None = Field(default=None, max_length=512, description="Optional Immich server URL to test")
    api_key: SecretStr | None = Field(default=None, max_length=512, description="Optional Immich API key to test")

    @field_validator("server_url", mode="before")
    @classmethod
    def _check_optional_server_url(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return None
            return _normalize_server_url(stripped)
        return value

    @field_validator("api_key", mode="before")
    @classmethod
    def _clean_optional_api_key(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value


class ImmichTestResponse(BaseModel):
    """Outcome of a connectivity and authentication test against Immich.

    Attributes:
        ok: ``True`` when the Immich server answered ``200`` to ``GET /api/users/me``.
        immich_user_name: Immich user's display name on success.
        immich_email: Immich user's email on success.
        message: Human-readable status or failure explanation.
    """

    ok: bool = Field(..., description="Whether the Immich connection and API key succeeded")
    immich_user_name: str | None = Field(default=None, description="Connected Immich user display name")
    immich_email: str | None = Field(default=None, description="Connected Immich user email")
    message: str = Field(..., description="Human-readable connection test result")


class ImmichActivityPhotoItem(BaseModel):
    """One Immich photo matched to an activity's time window, with signed proxy URLs.

    Attributes:
        asset_id: Immich asset identifier.
        original_filename: Original photo filename, if known.
        taken_at: UTC timestamp when the photo was taken, if available.
        latitude: EXIF GPS latitude in degrees, if available.
        longitude: EXIF GPS longitude in degrees, if available.
        width: Image width in pixels, if available.
        height: Image height in pixels, if available.
        thumbnail_url: Signed Endurain proxy URL for the preview thumbnail.
        original_url: Signed Endurain proxy URL for the full-resolution image.
    """

    asset_id: str = Field(..., description="Immich asset identifier")
    original_filename: str | None = Field(default=None, description="Original photo filename")
    taken_at: datetime | None = Field(default=None, description="UTC timestamp when the photo was taken")
    latitude: float | None = Field(default=None, description="EXIF GPS latitude in decimal degrees")
    longitude: float | None = Field(default=None, description="EXIF GPS longitude in decimal degrees")
    width: int | None = Field(default=None, description="Image width in pixels")
    height: int | None = Field(default=None, description="Image height in pixels")
    thumbnail_url: str = Field(..., description="Signed proxy URL for the preview thumbnail")
    original_url: str = Field(..., description="Signed proxy URL for the original image")


class ImmichActivityPhotosResponse(BaseModel):
    """Response for automatic Immich photo discovery on an activity.

    Attributes:
        configured: Whether the viewer has an Immich connection configured.
        enabled: Whether Immich photo lookup is enabled.
        items: Chronologically sorted Immich photos taken during the activity window.
        error: Non-fatal error message when Immich could not be reached.
    """

    configured: bool = Field(..., description="Whether Immich is configured for the owning user")
    enabled: bool = Field(..., description="Whether Immich lookup is enabled for the owning user")
    items: list[ImmichActivityPhotoItem] = Field(
        default_factory=list,
        description="Chronologically ordered Immich photos matched to the activity window",
    )
    error: str | None = Field(default=None, description="Friendly error message if Immich was temporarily unreachable")


class ImmichActivityPhotoSummariesRequest(BaseModel):
    """Batch request for Immich photo summaries across a page of activities.

    Attributes:
        activity_ids: Up to 50 activity UUIDs to summarize in a single Immich search call.
    """

    model_config = ConfigDict(extra="forbid")

    activity_ids: list[uuid.UUID] = Field(
        ...,
        max_length=immich_constants.MAX_BATCH_ACTIVITY_IDS,
        description="List of activity UUIDs to summarize (maximum 50)",
    )


class ImmichActivityPhotoSummary(BaseModel):
    """Summary of Immich photos matched to a single owned activity.

    Attributes:
        count: Total number of Immich photos matched to the activity's buffered time window.
        thumbnails: Up to three chronologically ordered signed thumbnail proxy URLs.
    """

    count: int = Field(..., ge=1, description="Total number of Immich photos matched to the activity")
    thumbnails: list[str] = Field(
        default_factory=list,
        description="Up to 3 chronologically ordered signed thumbnail proxy URLs",
    )


class ImmichActivityPhotoSummariesResponse(BaseModel):
    """Batch response mapping activity UUID strings to their Immich photo summary.

    Attributes:
        configured: Whether the authenticated user has an Immich connection configured.
        enabled: Whether Immich photo lookup is enabled.
        summaries: Map of activity UUID string to photo count and up to 3 signed thumbnail URLs.
        error: Non-fatal error message when Immich could not be reached.
    """

    configured: bool = Field(..., description="Whether Immich is configured for the authenticated user")
    enabled: bool = Field(..., description="Whether Immich lookup is enabled for the authenticated user")
    summaries: dict[str, ImmichActivityPhotoSummary] = Field(
        default_factory=dict,
        description="Map of activity UUID string to matched photo count and up to 3 signed thumbnail URLs",
    )
    error: str | None = Field(default=None, description="Friendly error message if Immich was temporarily unreachable")
