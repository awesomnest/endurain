"""Application service for Immich configuration, activity photo lookup, proxying, and import."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath

import jasil.providers as platform_providers
from sqlalchemy.orm import Session

import core.config as core_config
import core.cryptography as core_cryptography
import core.exceptions as core_exceptions
import core.file_uploads as core_file_uploads
import core.key_rotation as core_key_rotation
import core.logger as core_logger
import modules.activities.activity.integration_service as activity_integration
import modules.activities.activity_media.integration_service as activity_media_integration
import modules.activities.activity_media.schema as activity_media_schema
import modules.immich.client_service as immich_client_service
import modules.immich.constants as immich_constants
import modules.immich.contracts as immich_contracts
import modules.immich.crud as immich_crud
import modules.immich.schema as immich_schema
import modules.immich.serializers as immich_serializers
import modules.immich.signing as immich_signing

logger = core_logger.get_logger(__name__)


def _ensure_utc(dt: datetime) -> datetime:
    """Return a timezone-aware UTC datetime."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _resolve_import_filename(original_filename: str | None, content_type: str, asset_id: str) -> str:
    """Build a safe filename with an allowed image extension for Endurain activity media import."""
    base_name = PurePosixPath(original_filename or "").name
    extension = PurePosixPath(base_name).suffix.lower()
    if extension in core_file_uploads.IMAGE_CONTENT_TYPES:
        return f"immich_{asset_id}{extension}"
    mapped_extension = immich_constants.MEDIA_TYPE_TO_EXTENSION.get(content_type)
    if mapped_extension is not None:
        return f"immich_{asset_id}{mapped_extension}"
    raise core_exceptions.UnsupportedMediaTypeError("Unsupported Immich image format for activity media import")


def get_config(user_id: uuid.UUID, db: Session) -> immich_schema.ImmichConfigRead:
    """Return the signed-in user's public Immich configuration without exposing the API key.

    Args:
        user_id: Authenticated user's UUID.
        db: SQLAlchemy database session.

    Returns:
        Public Immich configuration view.
    """
    record = immich_crud.get_connection_by_user_id(user_id, db)
    return immich_serializers.to_config_read(record)


def update_config(
    user_id: uuid.UUID,
    body: immich_schema.ImmichConfigUpsert,
    db: Session,
) -> immich_schema.ImmichConfigRead:
    """Create or update the signed-in user's Immich configuration and commit.

    Args:
        user_id: Authenticated user's UUID.
        body: Validated configuration update payload.
        db: SQLAlchemy database session.

    Returns:
        Updated public Immich configuration view.
    """
    api_key = body.api_key.get_secret_value() if body.api_key is not None else None
    record = immich_crud.upsert_connection(
        user_id=user_id,
        server_url=body.server_url,
        api_key=api_key,
        enabled=body.enabled,
        time_buffer_minutes=body.time_buffer_minutes,
        db=db,
    )
    db.commit()
    logger.info("Immich configuration updated", extra=core_logger.context(user_id=user_id, enabled=record.enabled))
    return immich_serializers.to_config_read(record)


def delete_config(user_id: uuid.UUID, db: Session) -> None:
    """Delete the signed-in user's Immich connection row and commit.

    Args:
        user_id: Authenticated user's UUID.
        db: SQLAlchemy database session.
    """
    deleted = immich_crud.delete_connection(user_id, db)
    db.commit()
    if deleted:
        logger.info("Immich configuration deleted", extra=core_logger.context(user_id=user_id))


def test_connection(
    user_id: uuid.UUID,
    body: immich_schema.ImmichTestRequest | None,
    db: Session,
) -> immich_schema.ImmichTestResponse:
    """Test connectivity and API-key authentication against Immich ``GET /api/users/me``.

    Falls back to the user's stored server URL and/or API key when omitted from ``body``.
    Always returns a structured ``ImmichTestResponse`` (``ok: False`` on connection/auth errors).

    Args:
        user_id: Authenticated user's UUID.
        body: Optional partial or full override credentials.
        db: SQLAlchemy database session.

    Returns:
        Structured connection test result.
    """
    stored = immich_crud.get_connection_by_user_id(user_id, db)
    # Release DB read transaction before performing external HTTP I/O.
    db.rollback()

    server_url = body.server_url if (body is not None and body.server_url) else (stored.server_url if stored else None)
    if body is not None and body.api_key is not None:
        api_key: str | None = body.api_key.get_secret_value()
    elif stored is not None:
        try:
            api_key = core_cryptography.decrypt_token_fernet(stored.api_key)
        except (core_exceptions.CryptographyError, core_exceptions.UndecryptableError):
            logger.warning(
                "Failed to decrypt stored Immich API key during test",
                extra=core_logger.context(user_id=user_id),
            )
            return immich_schema.ImmichTestResponse(
                ok=False,
                message="Stored Immich API key could not be decrypted. Please re-enter and save your API key.",
            )
    else:
        api_key = None

    if not server_url or not api_key:
        return immich_schema.ImmichTestResponse(
            ok=False,
            message="Immich server URL and API key are required to test the connection.",
        )

    try:
        user_info = immich_client_service.get_current_user(server_url, api_key)
    except immich_client_service.ImmichClientError as err:
        logger.debug("Immich connection test failed", extra=core_logger.context(user_id=user_id))
        return immich_schema.ImmichTestResponse(ok=False, message=str(err))

    return immich_schema.ImmichTestResponse(
        ok=True,
        immich_user_name=user_info.name,
        immich_email=user_info.email,
        message="Connected to Immich",
    )


def _activity_buffered_window(
    start_time: datetime,
    end_time: datetime | None,
    total_elapsed_time: float | None,
    total_timer_time: float | None,
    buffer: timedelta,
) -> tuple[datetime, datetime]:
    """Compute an activity's buffered UTC ``(taken_after, taken_before)`` search window."""
    start_utc = _ensure_utc(start_time)
    if end_time is not None:
        end_utc = _ensure_utc(end_time)
    else:
        duration_seconds = total_elapsed_time or total_timer_time or immich_constants.DEFAULT_ACTIVITY_DURATION_SECONDS
        end_utc = start_utc + timedelta(seconds=float(duration_seconds))
    return start_utc - buffer, end_utc + buffer


def list_activity_photos(
    activity_id: uuid.UUID,
    user_id: uuid.UUID,
    db: Session,
) -> immich_schema.ImmichActivityPhotosResponse:
    """Query the owner's Immich server for photos taken during ``activity_id``.

    Returns an unconfigured empty payload when the caller does not own the activity
    (never leaking activity existence or Immich configuration). Degrades gracefully
    when Immich is temporarily offline by returning ``items=[]`` and a friendly ``error``.

    Args:
        activity_id: Activity UUID to match against Immich EXIF timestamps.
        user_id: Authenticated caller's UUID.
        db: SQLAlchemy database session.

    Returns:
        Matched photos with short-lived signed proxy URLs, or an empty/degraded response.
    """
    if not activity_integration.owns_activity(activity_id, user_id, db):
        return immich_schema.ImmichActivityPhotosResponse(configured=False, enabled=False, items=[], error=None)

    record = immich_crud.get_connection_by_user_id(user_id, db)
    if record is None:
        return immich_schema.ImmichActivityPhotosResponse(configured=False, enabled=False, items=[], error=None)
    if not record.enabled:
        return immich_schema.ImmichActivityPhotosResponse(configured=True, enabled=False, items=[], error=None)

    activity = activity_integration.get_readable_activity(activity_id, user_id, db)
    db.rollback()

    if activity.start_time is None:
        return immich_schema.ImmichActivityPhotosResponse(configured=True, enabled=True, items=[], error=None)

    buffer = timedelta(minutes=record.time_buffer_minutes)
    taken_after, taken_before = _activity_buffered_window(
        activity.start_time,
        activity.end_time,
        activity.total_elapsed_time,
        activity.total_timer_time,
        buffer,
    )

    try:
        api_key = core_cryptography.decrypt_token_fernet(record.api_key)
    except (core_exceptions.CryptographyError, core_exceptions.UndecryptableError):
        logger.warning(
            "Failed to decrypt stored Immich API key during activity photo lookup",
            extra=core_logger.context(user_id=user_id, activity_id=activity_id),
        )
        return immich_schema.ImmichActivityPhotosResponse(
            configured=True,
            enabled=True,
            items=[],
            error="Stored Immich API key could not be decrypted. Please re-save your Immich configuration.",
        )

    try:
        raw_assets = immich_client_service.search_photos_by_time_range(
            record.server_url,
            api_key,
            taken_after,
            taken_before,
        )
    except immich_client_service.ImmichClientError as err:
        logger.warning(
            "Immich photo lookup failed for activity",
            extra=core_logger.context(user_id=user_id, activity_id=activity_id),
        )
        return immich_schema.ImmichActivityPhotosResponse(
            configured=True,
            enabled=True,
            items=[],
            error=str(err),
        )

    items = [
        immich_schema.ImmichActivityPhotoItem(
            asset_id=asset.asset_id,
            original_filename=asset.original_filename,
            taken_at=asset.taken_at,
            latitude=asset.latitude,
            longitude=asset.longitude,
            width=asset.width,
            height=asset.height,
            thumbnail_url=immich_signing.asset_proxy_url(
                user_id,
                asset.asset_id,
                immich_constants.VARIANT_THUMBNAIL,
                root_path=core_config.ROOT_PATH,
            ),
            original_url=immich_signing.asset_proxy_url(
                user_id,
                asset.asset_id,
                immich_constants.VARIANT_ORIGINAL,
                root_path=core_config.ROOT_PATH,
            ),
        )
        for asset in raw_assets
    ]
    return immich_schema.ImmichActivityPhotosResponse(
        configured=True,
        enabled=True,
        items=items,
        error=None,
    )


def list_activity_photo_summaries(
    activity_ids: list[uuid.UUID],
    user_id: uuid.UUID,
    db: Session,
) -> immich_schema.ImmichActivityPhotoSummariesResponse:
    """Summarize Immich photos for a batch of owned activities across disjoint time windows.

    Merges overlapping activity windows and queries Immich concurrently per span so everyday
    photos taken between activities never crowd out older rides on the feed page.
    Returns immediately without calling Immich when the user has no enabled Immich
    configuration or none of the requested activities are owned with a valid ``start_time``.
    Degrades gracefully with HTTP 200 and a friendly ``error`` when Immich is unreachable.

    Args:
        activity_ids: Activity UUIDs from the caller's feed page.
        user_id: Authenticated caller's UUID.
        db: SQLAlchemy database session.

    Returns:
        Per-activity photo counts and up to 3 chronologically sorted signed thumbnail URLs.
    """
    record = immich_crud.get_connection_by_user_id(user_id, db)
    if record is None:
        return immich_schema.ImmichActivityPhotoSummariesResponse(
            configured=False,
            enabled=False,
            summaries={},
            error=None,
        )
    if not record.enabled:
        return immich_schema.ImmichActivityPhotoSummariesResponse(
            configured=True,
            enabled=False,
            summaries={},
            error=None,
        )
    if not activity_ids:
        return immich_schema.ImmichActivityPhotoSummariesResponse(
            configured=True,
            enabled=True,
            summaries={},
            error=None,
        )

    activity_refs = activity_integration.list_owned_activity_time_windows(activity_ids, user_id, db)
    # Release DB read transaction before performing external HTTP I/O.
    db.rollback()

    buffer = timedelta(minutes=record.time_buffer_minutes)
    windows: list[tuple[uuid.UUID, datetime, datetime]] = [
        (
            ref.id,
            *_activity_buffered_window(
                ref.start_time,
                ref.end_time,
                ref.total_elapsed_time,
                ref.total_timer_time,
                buffer,
            ),
        )
        for ref in activity_refs
        if ref.start_time is not None
    ]
    if not windows:
        return immich_schema.ImmichActivityPhotoSummariesResponse(
            configured=True,
            enabled=True,
            summaries={},
            error=None,
        )

    merged_spans = _merge_time_windows([(w_start, w_end) for _, w_start, w_end in windows])

    try:
        api_key = core_cryptography.decrypt_token_fernet(record.api_key)
    except (core_exceptions.CryptographyError, core_exceptions.UndecryptableError):
        logger.warning(
            "Failed to decrypt stored Immich API key during batch activity photo summary lookup",
            extra=core_logger.context(user_id=user_id, activity_count=len(windows)),
        )
        return immich_schema.ImmichActivityPhotoSummariesResponse(
            configured=True,
            enabled=True,
            summaries={},
            error="Stored Immich API key could not be decrypted. Please re-save your Immich configuration.",
        )

    def _query_span(span: tuple[datetime, datetime]) -> list[immich_contracts.ImmichRawAsset]:
        span_start, span_end = span
        return immich_client_service.search_photos_by_time_range(
            record.server_url,
            api_key,
            span_start,
            span_end,
            size=immich_constants.SEARCH_PAGE_SIZE,
        )

    raw_assets_by_id: dict[str, immich_contracts.ImmichRawAsset] = {}
    try:
        if len(merged_spans) == 1:
            span_results = [_query_span(merged_spans[0])]
        else:
            worker_count = min(immich_constants.BATCH_SEARCH_MAX_WORKERS, len(merged_spans))
            with ThreadPoolExecutor(max_workers=worker_count) as executor:
                span_results = list(executor.map(_query_span, merged_spans))
        for assets in span_results:
            for asset in assets:
                raw_assets_by_id.setdefault(asset.asset_id, asset)
    except immich_client_service.ImmichClientError as err:
        logger.warning(
            "Immich batch photo summary lookup failed",
            extra=core_logger.context(user_id=user_id, activity_count=len(windows)),
        )
        return immich_schema.ImmichActivityPhotoSummariesResponse(
            configured=True,
            enabled=True,
            summaries={},
            error=str(err),
        )

    matched_by_activity: dict[uuid.UUID, list[tuple[datetime, str]]] = {}
    for asset in raw_assets_by_id.values():
        if asset.taken_at is None:
            continue
        taken_at_utc = _ensure_utc(asset.taken_at)
        for act_id, w_start, w_end in windows:
            if w_start <= taken_at_utc <= w_end:
                matched_by_activity.setdefault(act_id, []).append((taken_at_utc, asset.asset_id))

    summaries: dict[str, immich_schema.ImmichActivityPhotoSummary] = {}
    for act_id, matched in matched_by_activity.items():
        matched.sort(key=lambda pair: (pair[0], pair[1]))
        thumbnails = [
            immich_signing.asset_proxy_url(
                user_id,
                asset_id,
                immich_constants.VARIANT_THUMBNAIL,
                root_path=core_config.ROOT_PATH,
            )
            for _, asset_id in matched[: immich_constants.MAX_SUMMARY_THUMBNAILS]
        ]
        summaries[str(act_id)] = immich_schema.ImmichActivityPhotoSummary(
            count=len(matched),
            thumbnails=thumbnails,
        )

    return immich_schema.ImmichActivityPhotoSummariesResponse(
        configured=True,
        enabled=True,
        summaries=summaries,
        error=None,
    )


def _merge_time_windows(spans: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """Merge overlapping or adjacent UTC time windows into minimal disjoint search spans."""
    if not spans:
        return []
    ordered = sorted(spans, key=lambda span: (span[0], span[1]))
    merged: list[tuple[datetime, datetime]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def proxy_asset(
    asset_id: str,
    variant: str,
    token: str,
    db: Session,
) -> tuple[bytes, str]:
    """Validate a signed Immich capability token and fetch the proxied image bytes.

    Args:
        asset_id: Immich asset identifier from the URL path.
        variant: ``"thumbnail"`` or ``"original"``.
        token: Short-lived signed capability token ``t``.
        db: SQLAlchemy database session.

    Returns:
        Tuple of ``(image_bytes, sanitized_content_type)``.

    Raises:
        UnauthenticatedError: When the token is invalid, expired, or mismatched.
        NotFoundError: When the user has no enabled Immich connection or the asset does not exist.
        DependencyFailedError: When Immich rejects the stored API key.
        UpstreamError: When Immich cannot be reached or fails.
    """
    user_id = immich_signing.verify_asset_token(asset_id, variant, token)
    if user_id is None:
        logger.warning(
            "Rejected Immich asset proxy request with invalid or expired token",
            extra=core_logger.context(asset_id=asset_id, variant=variant),
        )
        raise core_exceptions.UnauthenticatedError("Invalid or expired Immich asset token")

    record = immich_crud.get_connection_by_user_id(user_id, db)
    db.rollback()
    if record is None or not record.enabled:
        raise core_exceptions.NotFoundError("Immich asset not found")

    api_key = core_cryptography.decrypt_token_fernet(record.api_key)
    try:
        return immich_client_service.download_asset_bytes(record.server_url, api_key, asset_id, variant)
    except immich_client_service.ImmichNotFoundError as err:
        raise core_exceptions.NotFoundError("Immich asset not found") from err
    except immich_client_service.ImmichAuthError as err:
        raise core_exceptions.DependencyFailedError(str(err)) from err
    except immich_client_service.ImmichClientError as err:
        raise core_exceptions.UpstreamError(str(err)) from err


def import_activity_photo(
    activity_id: uuid.UUID,
    asset_id: str,
    user_id: uuid.UUID,
    storage: platform_providers.StorageProvider,
    db: Session,
) -> activity_media_schema.ActivityMediaRead:
    """Import an original Immich photo into Endurain's owned activity media storage.

    Args:
        activity_id: Owning user's activity UUID.
        asset_id: Immich asset identifier to copy.
        user_id: Authenticated user's UUID.
        storage: Endurain blob-storage provider.
        db: SQLAlchemy database session.

    Returns:
        The newly created (or deduplicated existing) ``ActivityMediaRead`` record.

    Raises:
        NotFoundError: When the activity is not owned by the caller or the Immich asset does not exist.
        DependencyFailedError: When Immich is not configured/enabled or rejects credentials.
        PayloadTooLargeError: When the Immich photo exceeds Endurain's image upload limit.
        UnsupportedMediaTypeError: When the image format is not accepted by Endurain.
        UpstreamError: When Immich is unreachable or fails.
    """
    if not activity_integration.owns_activity(activity_id, user_id, db):
        raise core_exceptions.NotFoundError("Activity not found")

    record = immich_crud.get_connection_by_user_id(user_id, db)
    if record is None or not record.enabled:
        raise core_exceptions.DependencyFailedError("Immich integration is not configured or disabled")

    api_key = core_cryptography.decrypt_token_fernet(record.api_key)
    # Release DB read transaction before performing external HTTP I/O.
    db.rollback()

    try:
        asset_info = immich_client_service.fetch_asset_info(record.server_url, api_key, asset_id)
        max_image_bytes = core_file_uploads.max_bytes_for(core_file_uploads.UploadKind.IMAGE)
        data, content_type = immich_client_service.download_asset_bytes(
            record.server_url,
            api_key,
            asset_id,
            immich_constants.VARIANT_ORIGINAL,
            max_bytes=max_image_bytes,
        )
    except immich_client_service.ImmichNotFoundError as err:
        raise core_exceptions.NotFoundError("Immich asset not found") from err
    except immich_client_service.ImmichAuthError as err:
        raise core_exceptions.DependencyFailedError(str(err)) from err
    except immich_client_service.ImmichClientError as err:
        raise core_exceptions.UpstreamError(str(err)) from err

    raw_original_name = asset_info.get("originalFileName")
    original_filename = raw_original_name if isinstance(raw_original_name, str) else None
    safe_filename = _resolve_import_filename(original_filename, content_type, asset_id)
    core_file_uploads.validate_bytes_sync(
        data,
        kind=core_file_uploads.UploadKind.IMAGE,
        filename=safe_filename,
    )

    media_read = activity_media_integration.store_activity_media(
        activity_id,
        user_id,
        safe_filename,
        data,
        storage,
        db,
    )
    logger.info(
        "Imported Immich photo into activity media",
        extra=core_logger.context(user_id=user_id, activity_id=activity_id, asset_id=asset_id, media_id=media_read.id),
    )
    return media_read


def reencrypt_stored_secrets(db: Session) -> None:
    """Re-encrypt stored Immich API keys under the first ``FERNET_KEY``; no-op when only one key is configured.

    Args:
        db: SQLAlchemy database session.
    """
    core_key_rotation.reencrypt_in_batches(
        "immich",
        lambda after_id, limit: immich_crud.stage_reencrypt_batch(after_id, limit, db),
        db,
    )
