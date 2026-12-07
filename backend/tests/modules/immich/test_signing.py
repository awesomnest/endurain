"""Tests for signed capability tokens and proxy URLs in modules.immich.signing."""

import uuid

import pytest

import modules.immich.constants as immich_constants
import modules.immich.signing as immich_signing


def test_sign_and_verify_round_trip(signing_secret: str) -> None:
    user_id = uuid.uuid4()
    asset_id = "asset-123-abc"
    token = immich_signing.sign_asset_token(user_id, asset_id, immich_constants.VARIANT_THUMBNAIL)

    assert immich_signing.verify_asset_token(asset_id, immich_constants.VARIANT_THUMBNAIL, token) == user_id
    # Wrong variant must fail.
    assert immich_signing.verify_asset_token(asset_id, immich_constants.VARIANT_ORIGINAL, token) is None
    # Wrong asset_id must fail.
    assert immich_signing.verify_asset_token("other-asset", immich_constants.VARIANT_THUMBNAIL, token) is None
    # Tampered token must fail.
    assert immich_signing.verify_asset_token(asset_id, immich_constants.VARIANT_THUMBNAIL, f"{token}x") is None
    # Empty token must fail.
    assert immich_signing.verify_asset_token(asset_id, immich_constants.VARIANT_THUMBNAIL, "") is None


def test_asset_proxy_url_matches_api_contract(signing_secret: str) -> None:
    user_id = uuid.uuid4()
    thumb = immich_signing.asset_proxy_url(user_id, "uuid-1", immich_constants.VARIANT_THUMBNAIL)
    orig = immich_signing.asset_proxy_url(user_id, "uuid-1", immich_constants.VARIANT_ORIGINAL)

    assert thumb.startswith("/api/v1/immich/assets/uuid-1/thumbnail?t=")
    assert orig.startswith("/api/v1/immich/assets/uuid-1/original?t=")

    thumb_token = thumb.split("?t=", 1)[1]
    orig_token = orig.split("?t=", 1)[1]
    assert immich_signing.verify_asset_token("uuid-1", immich_constants.VARIANT_THUMBNAIL, thumb_token) == user_id
    assert immich_signing.verify_asset_token("uuid-1", immich_constants.VARIANT_ORIGINAL, orig_token) == user_id


def test_unsupported_variant_raises(signing_secret: str) -> None:
    with pytest.raises(ValueError, match="Unsupported Immich asset variant"):
        immich_signing.sign_asset_token(uuid.uuid4(), "asset-1", "preview")
