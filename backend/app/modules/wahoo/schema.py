"""Pydantic request and response schemas for the Wahoo Cloud API routes."""

from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

import modules.wahoo.constants as wahoo_constants


def _validate_redirect_uri(value: str) -> str:
    """Ensure an OAuth redirect URI uses ``https`` or local ``http`` with a hostname.

    Args:
        value: Candidate redirect URI string.

    Returns:
        The validated URI string.

    Raises:
        ValueError: When the URI is missing a valid scheme or hostname.
    """
    parsed = urlparse(value)
    scheme = parsed.scheme.lower()
    if scheme == "https" and parsed.netloc:
        return value
    if scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}:
        return value
    raise ValueError("redirect_uri must be an https URL (or http on localhost)")


class WahooStatusRead(BaseModel):
    """Public status of a user's Wahoo Cloud API integration.

    Attributes:
        client_configured: Whether Wahoo OAuth client credentials are stored.
        linked: Whether the user currently holds Wahoo OAuth tokens.
        wahoo_user_id: Linked Wahoo athlete identifier, if known.
        last_synced_at: UTC timestamp of the last successful workout window sync.
        version: Optimistic-concurrency counter surfaced in the ``ETag`` header.
    """

    client_configured: bool = Field(..., description="Whether Wahoo OAuth client credentials are configured")
    linked: bool = Field(..., description="Whether the account is linked to Wahoo")
    wahoo_user_id: str | None = Field(default=None, description="Linked Wahoo athlete identifier")
    last_synced_at: datetime | None = Field(default=None, description="UTC timestamp of the last successful sync")
    version: int = Field(default=0, ge=0, description="Optimistic-concurrency counter, also sent as the ETag")


class WahooClientCredentials(BaseModel):
    """Per-user Wahoo Cloud API application credentials.

    Attributes:
        client_id: Wahoo API application client ID.
        client_secret: Wahoo API application client secret.
    """

    model_config = ConfigDict(extra="forbid")

    client_id: str = Field(min_length=1, max_length=255, description="Wahoo API application client ID")
    client_secret: SecretStr = Field(min_length=1, max_length=255, description="Wahoo API application client secret")


class WahooStateRequest(BaseModel):
    """Request to begin a Wahoo OAuth authorization flow.

    Attributes:
        redirect_uri: OAuth callback URI registered with the Wahoo application.
        mobile_handoff: When ``True``, prefix the issued state with ``mob.`` so the web
            callback redirects back to the mobile app.
    """

    model_config = ConfigDict(extra="forbid")

    redirect_uri: str = Field(
        min_length=1,
        max_length=2048,
        description="OAuth callback URI registered with the Wahoo application",
    )
    mobile_handoff: bool = Field(
        default=False,
        description="When true, prefix the issued OAuth state with 'mob.' for mobile callback handoff",
    )

    @field_validator("redirect_uri")
    @classmethod
    def _check_redirect_uri(cls, value: str) -> str:
        return _validate_redirect_uri(value)


class WahooStateResponse(BaseModel):
    """One-time state and Wahoo authorization URL for starting an OAuth link.

    Attributes:
        state: Opaque one-time OAuth state token.
        authorize_url: Full Wahoo OAuth authorization URL to open in the browser.
    """

    state: str = Field(..., description="One-time OAuth state token to send back on callback")
    authorize_url: str = Field(..., description="Wahoo OAuth authorization URL")


class WahooLinkRequest(BaseModel):
    """OAuth callback values used to exchange a Wahoo authorization code for tokens.

    Attributes:
        code: Authorization code returned by Wahoo.
        state: One-time OAuth state issued by ``POST /state``.
        redirect_uri: Exact redirect URI used in the authorization request.
    """

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=512, description="Authorization code returned by Wahoo")
    state: str = Field(
        min_length=wahoo_constants.OAUTH_STATE_MIN_LENGTH,
        max_length=128,
        description="One-time OAuth state returned by Wahoo",
    )
    redirect_uri: str = Field(
        min_length=1,
        max_length=2048,
        description="Redirect URI matching the authorization request",
    )

    @field_validator("redirect_uri")
    @classmethod
    def _check_redirect_uri(cls, value: str) -> str:
        return _validate_redirect_uri(value)
