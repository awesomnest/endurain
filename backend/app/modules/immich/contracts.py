"""Internal data transfer objects for the Immich integration module."""

import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ImmichConnectionRecord:
    """Detached persistence projection of a row in ``immich_connections``.

    Attributes:
        id: Primary key UUID.
        user_id: Owning user UUID.
        server_url: Normalized base URL of the user's Immich instance (no trailing slash).
        api_key: Fernet-encrypted Immich API key.
        enabled: Whether automatic Immich photo lookup is enabled.
        time_buffer_minutes: Window padding before and after an activity, in minutes.
        created_at: UTC creation timestamp.
        updated_at: UTC last-update timestamp.
    """

    id: uuid.UUID
    user_id: uuid.UUID
    server_url: str
    api_key: str
    enabled: bool
    time_buffer_minutes: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ImmichUserInfo:
    """Identity returned by Immich ``GET /api/users/me``.

    Attributes:
        name: Immich display name, if present.
        email: Immich account email, if present.
    """

    name: str | None
    email: str | None


@dataclass(frozen=True)
class ImmichRawAsset:
    """One image asset parsed from Immich ``POST /api/search/metadata``.

    Attributes:
        asset_id: Immich asset identifier.
        original_filename: Original camera/upload filename, if present.
        taken_at: Timezone-aware UTC instant the photo was taken, if available.
        latitude: EXIF GPS latitude in degrees, if available.
        longitude: EXIF GPS longitude in degrees, if available.
        width: Image width in pixels, if available.
        height: Image height in pixels, if available.
    """

    asset_id: str
    original_filename: str | None
    taken_at: datetime | None
    latitude: float | None
    longitude: float | None
    width: int | None
    height: int | None
