"""Signed, short-lived capability tokens and proxy URLs for Immich assets.

Each token binds ``user_id``, ``asset_id``, and ``variant`` (``thumbnail`` or
``original``) under a dedicated salt derived from ``SECRET_KEY`` via
:mod:`core.signing`, expiring after one hour. This allows ``<img src>`` and
Flutter ``Image.network`` to fetch photos through Endurain without exposing the
user's Immich API key or requiring an Authorization header.
"""

import uuid

import core.signing as core_signing
import modules.immich.constants as immich_constants

_SIGNER = core_signing.CapabilitySigner(
    salt=immich_constants.ASSET_SIGNING_SALT,
    max_age_seconds=immich_constants.ASSET_TOKEN_MAX_AGE_SECONDS,
    bucket_seconds=immich_constants.ASSET_TOKEN_BUCKET_SECONDS,
)


def sign_asset_token(user_id: uuid.UUID, asset_id: str, variant: str) -> str:
    """Mint a signed capability token binding ``user_id``, ``asset_id``, and ``variant``.

    Args:
        user_id: Owner of the Immich connection used to proxy the asset.
        asset_id: Immich asset identifier.
        variant: Asset variant (``"thumbnail"`` or ``"original"``).

    Returns:
        URL-safe signed capability token.

    Raises:
        ValueError: When ``variant`` is not a recognized asset variant.
    """
    if variant not in immich_constants.VALID_ASSET_VARIANTS:
        raise ValueError(f"Unsupported Immich asset variant: {variant}")
    return _SIGNER.sign({"u": str(user_id), "a": asset_id, "v": variant})


def verify_asset_token(asset_id: str, variant: str, token: str) -> uuid.UUID | None:
    """Verify a signed Immich asset token and return the bound ``user_id``.

    Args:
        asset_id: Immich asset identifier from the request path.
        variant: Expected asset variant (``"thumbnail"`` or ``"original"``).
        token: Query-parameter capability token ``t``.

    Returns:
        The owning ``user_id`` when the signature, expiry, asset ID, and variant all match;
        otherwise ``None``.
    """
    if variant not in immich_constants.VALID_ASSET_VARIANTS or not token:
        return None
    payload = _SIGNER.load(token)
    if not isinstance(payload, dict):
        return None
    if payload.get("a") != asset_id or payload.get("v") != variant:
        return None
    raw_user_id = payload.get("u")
    if not isinstance(raw_user_id, str):
        return None
    try:
        return uuid.UUID(raw_user_id)
    except ValueError:
        return None


def asset_proxy_url(user_id: uuid.UUID, asset_id: str, variant: str, *, root_path: str = "/api/v1") -> str:
    """Build a signed relative proxy URL for an Immich asset thumbnail or original.

    Args:
        user_id: Owning user's UUID.
        asset_id: Immich asset identifier.
        variant: ``"thumbnail"`` or ``"original"``.
        root_path: API root prefix (e.g. ``"/api/v1"``).

    Returns:
        Path-relative URL under ``{root_path}/immich/assets/...``.
    """
    token = sign_asset_token(user_id, asset_id, variant)
    return f"{root_path}/immich/assets/{asset_id}/{variant}?t={token}"
