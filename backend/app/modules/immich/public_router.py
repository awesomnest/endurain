"""Token-gated proxy routes serving Immich photo thumbnails and originals.

Intentionally unauthenticated so browsers (``<img src>``) and mobile clients
(``Image.network``) can render photos directly using short-lived signed tokens
bound to ``(user_id, asset_id, variant)`` without exposing the Immich API key.
"""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

import core.dependencies as core_dependencies
import core.openapi_contract as core_openapi_contract
import core.rate_limit as core_rate_limit
import modules.immich.constants as immich_constants
import modules.immich.dependencies as immich_dependencies
import modules.immich.service as immich_service

router = APIRouter()

_PROXY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": f"private, max-age={immich_constants.ASSET_CACHE_MAX_AGE_SECONDS}",
}


@router.get(
    "/assets/{asset_id}/thumbnail",
    response_class=Response,
    responses=core_openapi_contract.binary_response("image/*", description="Proxied Immich preview thumbnail."),
)
@core_rate_limit.limiter.limit(core_rate_limit.PUBLIC_READ)
def proxy_immich_asset_thumbnail(
    request: Request,
    asset_id: immich_dependencies.ImmichAssetId,
    token: Annotated[str, Query(alias="t", description="Signed Immich asset access token")],
    db: core_dependencies.DbSession,
) -> Response:
    """Proxy an Immich preview thumbnail after verifying its short-lived capability token."""
    data, content_type = immich_service.proxy_asset(asset_id, immich_constants.VARIANT_THUMBNAIL, token, db)
    return Response(content=data, media_type=content_type, headers=_PROXY_HEADERS)


@router.get(
    "/assets/{asset_id}/original",
    response_class=Response,
    responses=core_openapi_contract.binary_response("image/*", description="Proxied Immich original photo."),
)
@core_rate_limit.limiter.limit(core_rate_limit.PUBLIC_READ)
def proxy_immich_asset_original(
    request: Request,
    asset_id: immich_dependencies.ImmichAssetId,
    token: Annotated[str, Query(alias="t", description="Signed Immich asset access token")],
    db: core_dependencies.DbSession,
) -> Response:
    """Proxy an Immich original photo after verifying its short-lived capability token."""
    data, content_type = immich_service.proxy_asset(asset_id, immich_constants.VARIANT_ORIGINAL, token, db)
    return Response(content=data, media_type=content_type, headers=_PROXY_HEADERS)
