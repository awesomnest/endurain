"""Internal value types shared across the Wahoo module layers."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class WahooConnectionRecord:
    """Detached representation of a stored ``wahoo_connections`` row.

    Secret fields hold their Fernet ciphertexts exactly as stored in the database.

    Attributes:
        id: Primary key UUID.
        user_id: Owning user UUID.
        client_id: Fernet-encrypted Wahoo client ID, or ``None``.
        client_secret: Fernet-encrypted Wahoo client secret, or ``None``.
        access_token: Fernet-encrypted Wahoo access token, or ``None``.
        refresh_token: Fernet-encrypted Wahoo refresh token, or ``None``.
        token_expires_at: Access token expiry timestamp, or ``None``.
        wahoo_user_id: Wahoo athlete ID, or ``None``.
        last_synced_at: Last successful sync timestamp, or ``None``.
        created_at: Row creation timestamp.
        updated_at: Row update timestamp.
        version: Optimistic-concurrency counter.
    """

    id: uuid.UUID
    user_id: uuid.UUID
    client_id: str | None
    client_secret: str | None
    access_token: str | None
    refresh_token: str | None
    token_expires_at: datetime | None
    wahoo_user_id: str | None
    last_synced_at: datetime | None
    created_at: datetime
    updated_at: datetime
    version: int


@dataclass(frozen=True)
class WahooTokenPayload:
    """OAuth tokens returned by Wahoo's ``POST /oauth/token`` endpoint.

    Attributes:
        access_token: Plaintext OAuth access token.
        refresh_token: Plaintext single-use OAuth refresh token, if returned.
        expires_at: Computed UTC expiry timestamp.
        token_type: OAuth token type (typically ``Bearer``).
        scope: Space-separated granted scopes, if returned.
    """

    access_token: str
    refresh_token: str | None
    expires_at: datetime
    token_type: str | None = None
    scope: str | None = None


@dataclass(frozen=True)
class WahooUserProfile:
    """Authenticated athlete profile returned by ``GET /v1/user``.

    Attributes:
        wahoo_user_id: Stringified Wahoo athlete ID.
    """

    wahoo_user_id: str


@dataclass(frozen=True)
class WahooWorkoutPage:
    """One page of workouts returned by ``GET /v1/workouts``.

    Attributes:
        workouts: Raw workout objects from the page.
        total: Total workout count reported by Wahoo, when present.
        page: Current 1-indexed page number.
        per_page: Page size reported or requested.
    """

    workouts: list[dict[str, Any]]
    total: int | None
    page: int
    per_page: int
