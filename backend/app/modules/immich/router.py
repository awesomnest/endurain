"""Authenticated Immich integration routes: configuration, testing, activity photos, and import."""

from fastapi import APIRouter, Request, Security, status

import core.dependencies as core_dependencies
import core.rate_limit as core_rate_limit
import modules.activities.activity.dependencies as activity_dependencies
import modules.activities.activity_media.schema as activity_media_schema
import modules.auth.dependencies as auth_dependencies
import modules.immich.dependencies as immich_dependencies
import modules.immich.schema as immich_schema
import modules.immich.service as immich_service

router = APIRouter()


@router.get(
    "/config",
    response_model=immich_schema.ImmichConfigRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_immich_config(
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> immich_schema.ImmichConfigRead:
    """Return the signed-in user's Immich integration configuration without exposing the API key."""
    return immich_service.get_config(token_user_id, db)


@router.put(
    "/config",
    response_model=immich_schema.ImmichConfigRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def update_immich_config(
    request: Request,
    body: immich_schema.ImmichConfigUpsert,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> immich_schema.ImmichConfigRead:
    """Create or update the signed-in user's Immich server URL, encrypted API key, and lookup settings."""
    return immich_service.update_config(token_user_id, body, db)


@router.delete(
    "/config",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def delete_immich_config(
    request: Request,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> None:
    """Delete the signed-in user's Immich connection configuration."""
    immich_service.delete_config(token_user_id, db)


@router.post(
    "/test",
    response_model=immich_schema.ImmichTestResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def test_immich_connection(
    request: Request,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    body: immich_schema.ImmichTestRequest | None = None,
) -> immich_schema.ImmichTestResponse:
    """Test connectivity and API-key authentication against the configured or supplied Immich server."""
    return immich_service.test_connection(token_user_id, body, db)


@router.post(
    "/activities/photo-summaries",
    response_model=immich_schema.ImmichActivityPhotoSummariesResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.EXPENSIVE_READ)
def list_immich_activity_photo_summaries(
    request: Request,
    body: immich_schema.ImmichActivityPhotoSummariesRequest,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> immich_schema.ImmichActivityPhotoSummariesResponse:
    """Return Immich photo counts and up to 3 signed thumbnail URLs for a batch of owned activities."""
    return immich_service.list_activity_photo_summaries(body.activity_ids, token_user_id, db)


@router.get(
    "/activities/{activity_id}/photos",
    response_model=immich_schema.ImmichActivityPhotosResponse,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def list_immich_activity_photos(
    activity_id: activity_dependencies.ActivityId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> immich_schema.ImmichActivityPhotosResponse:
    """Return Immich photos taken during an owned activity's time window, with signed proxy URLs."""
    return immich_service.list_activity_photos(activity_id, token_user_id, db)


@router.post(
    "/activities/{activity_id}/photos/{asset_id}/import",
    status_code=status.HTTP_201_CREATED,
    response_model=activity_media_schema.ActivityMediaRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.UPLOAD)
def import_immich_activity_photo(
    request: Request,
    activity_id: activity_dependencies.ActivityId,
    asset_id: immich_dependencies.ImmichAssetId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    storage: core_dependencies.Storage,
) -> activity_media_schema.ActivityMediaRead:
    """Copy an Immich photo into the owned activity's native Endurain media gallery."""
    return immich_service.import_activity_photo(activity_id, asset_id, token_user_id, storage, db)
