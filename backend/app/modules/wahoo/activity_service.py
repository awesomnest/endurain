"""Wahoo Cloud API activity sync: refresh tokens, fetch workouts, download FIT files, and ingest."""

import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import core.cryptography as core_cryptography
import core.database as core_database
import core.exceptions as core_exceptions
import core.file_uploads as file_uploads
import core.logger as core_logger
import modules.activities.activity.schema as activity_schema
import modules.activities.activity_ingestion.contracts as activity_ingestion_contracts
import modules.activities.activity_ingestion.integration_service as activity_ingestion_integration
import modules.wahoo.client_service as wahoo_client_service
import modules.wahoo.constants as wahoo_constants
import modules.wahoo.contracts as wahoo_contracts
import modules.wahoo.crud as wahoo_crud

logger = core_logger.get_logger(__name__)


def _to_utc(value: datetime) -> datetime:
    """Normalize a datetime to timezone-aware UTC.

    Args:
        value: Naive (assumed UTC) or timezone-aware datetime.

    Returns:
        Timezone-aware UTC datetime.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _parse_workout_starts(workout: dict[str, Any]) -> datetime | None:
    """Parse a Wahoo workout's ``starts`` ISO-8601 timestamp as UTC.

    Args:
        workout: Raw Wahoo workout payload.

    Returns:
        UTC datetime when ``starts`` is present and valid, else ``None``.
    """
    raw = workout.get("starts")
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return _to_utc(parsed)


def _extract_fit_url(workout: dict[str, Any]) -> str | None:
    """Extract the signed ``.fit`` file URL from ``workout_summary.file.url``.

    Args:
        workout: Raw Wahoo workout payload.

    Returns:
        The HTTPS URL string when present, else ``None``.
    """
    summary = workout.get("workout_summary")
    if not isinstance(summary, dict):
        return None
    file_info = summary.get("file")
    if not isinstance(file_info, dict):
        return None
    url = file_info.get("url")
    return url if isinstance(url, str) and url else None


def _token_needs_refresh(expires_at: datetime | None) -> bool:
    """Report whether the stored access token is missing expiry or expires within 5 minutes.

    Args:
        expires_at: Stored token expiry timestamp, or ``None``.

    Returns:
        ``True`` when the token should be refreshed before making API calls.
    """
    if expires_at is None:
        return True
    leeway = timedelta(seconds=wahoo_constants.TOKEN_REFRESH_LEEWAY_SECONDS)
    return datetime.now(UTC) >= _to_utc(expires_at) - leeway


def _clear_revoked_tokens(user_id: uuid.UUID, expected_refresh_token: str | None) -> None:
    """Clear stored Wahoo tokens after Wahoo rejects authentication, using CAS on refresh token.

    Args:
        user_id: The owning user's UUID.
        expected_refresh_token: The encrypted refresh token read when the sync started.
    """
    if expected_refresh_token is None:
        return
    with core_database.SessionLocal() as db:
        cleared = wahoo_crud.clear_tokens_if_refresh_token(user_id, expected_refresh_token, db)
        if cleared:
            db.commit()
        else:
            db.rollback()
    logger.warning(
        "Wahoo token revoked; cleared stored tokens so sync stops until relinked",
        extra=core_logger.context(user_id=user_id, cleared=cleared),
    )


def _ensure_fresh_access_token(
    user_id: uuid.UUID,
    connection: wahoo_contracts.WahooConnectionRecord,
) -> tuple[str, str | None] | None:
    """Return a valid decrypted ``(access_token, encrypted_refresh_token)``, refreshing if due.

    Network calls execute with no database session open. Token rotation commits
    through :func:`wahoo_crud.replace_tokens_if_refresh_token` so single-use
    Wahoo refresh tokens are updated atomically.

    Args:
        user_id: The owning user's UUID.
        connection: Detached connection record loaded at sync start.

    Returns:
        ``(plaintext_access_token, encrypted_refresh_token)`` ready for API calls, or ``None``
        when the account is unlinked or Wahoo rejected the refresh token.
    """
    if connection.access_token is None or connection.client_id is None or connection.client_secret is None:
        return None

    if not _token_needs_refresh(connection.token_expires_at):
        return (
            core_cryptography.decrypt_token_fernet(connection.access_token),
            connection.refresh_token,
        )

    if connection.refresh_token is None:
        logger.warning(
            "Wahoo access token expired with no refresh token stored",
            extra=core_logger.context(user_id=user_id),
        )
        return None

    client_id = core_cryptography.decrypt_token_fernet(connection.client_id)
    client_secret = core_cryptography.decrypt_token_fernet(connection.client_secret)
    plaintext_refresh = core_cryptography.decrypt_token_fernet(connection.refresh_token)

    try:
        refreshed = wahoo_client_service.refresh_access_token(client_id, client_secret, plaintext_refresh)
    except wahoo_client_service.WahooTokenRevokedError:
        _clear_revoked_tokens(user_id, connection.refresh_token)
        return None

    with core_database.SessionLocal() as db:
        updated = wahoo_crud.replace_tokens_if_refresh_token(
            user_id,
            connection.refresh_token,
            refreshed.access_token,
            refreshed.refresh_token,
            refreshed.expires_at,
            db,
        )
        if updated:
            db.commit()
            current = wahoo_crud.get_connection_by_user_id(user_id, db)
        else:
            db.rollback()
            current = wahoo_crud.get_connection_by_user_id(user_id, db)

    if updated:
        logger.debug("Wahoo OAuth tokens refreshed", extra=core_logger.context(user_id=user_id))
        return (
            refreshed.access_token,
            current.refresh_token if current is not None else connection.refresh_token,
        )

    logger.warning(
        "Wahoo refresh token changed concurrently; reusing stored connection state",
        extra=core_logger.context(user_id=user_id),
    )
    if current is None or current.access_token is None:
        return None
    return (
        core_cryptography.decrypt_token_fernet(current.access_token),
        current.refresh_token,
    )


def _fetch_workouts_in_window(
    access_token: str,
    window_start: datetime,
    window_end: datetime,
) -> list[dict[str, Any]]:
    """Paginate ``GET /v1/workouts`` and collect workouts starting inside ``[window_start, window_end]``.

    Args:
        access_token: Valid Wahoo OAuth access token.
        window_start: Inclusive UTC start of the sync window.
        window_end: Inclusive UTC end of the sync window.

    Returns:
        Workouts whose ``starts`` timestamp falls within ``[window_start, window_end]``.
    """
    matched: list[dict[str, Any]] = []
    per_page = wahoo_constants.DEFAULT_WORKOUTS_PER_PAGE
    for page_num in range(1, wahoo_constants.MAX_WORKOUT_PAGES + 1):
        page = wahoo_client_service.list_workouts(access_token, page=page_num, per_page=per_page)
        if not page.workouts:
            break

        parsed_times: list[datetime] = []
        for workout in page.workouts:
            starts = _parse_workout_starts(workout)
            if starts is None:
                continue
            parsed_times.append(starts)
            if window_start <= starts <= window_end:
                matched.append(workout)

        if page.total is not None and page.page * page.per_page >= page.total:
            break
        if len(page.workouts) < page.per_page:
            break
        # Wahoo lists workouts newest-first; once an entire page predates window_start, stop paging.
        if parsed_times and all(ts < window_start for ts in parsed_times):
            break

    return matched


def _download_and_ingest_workout(
    workout: dict[str, Any],
    user_id: uuid.UUID,
    encrypted_refresh_token: str | None,
) -> list[activity_schema.ActivityRead]:
    """Download one Wahoo workout's FIT file and hand it to activity ingestion.

    The HTTP download runs with no database session open. The file is staged in a
    temporary directory, validated via :func:`core.file_uploads.save_validated_bytes_sync`,
    and ingested inside a short database session.

    Args:
        workout: Raw Wahoo workout payload.
        user_id: The owning user's UUID.
        encrypted_refresh_token: Encrypted refresh token used for CAS cleanup on 401.

    Returns:
        Activities persisted from the downloaded FIT file.

    Raises:
        WindowStoppedError: When Wahoo answers 401 and the connection has been cleared.
        TooManyRequestsError: When Wahoo rate limits the download.
    """
    workout_id = workout.get("id", "unknown")
    raw_name = workout.get("name")
    activity_name = raw_name if isinstance(raw_name, str) and raw_name.strip() else None

    file_url = _extract_fit_url(workout)
    if file_url is None:
        logger.debug(
            "Skipping Wahoo workout without a FIT file URL",
            extra=core_logger.context(user_id=user_id, workout_id=workout_id),
        )
        return []

    try:
        fit_bytes = wahoo_client_service.download_fit_file(file_url)
    except wahoo_client_service.WahooTokenRevokedError as err:
        _clear_revoked_tokens(user_id, encrypted_refresh_token)
        raise activity_ingestion_integration.WindowStoppedError from err

    safe_stem = str(workout_id).replace("/", "_").replace("\\", "_")
    with tempfile.TemporaryDirectory(prefix="wahoo-activity-") as work_dir:
        try:
            file_path = file_uploads.save_validated_bytes_sync(
                fit_bytes,
                kind=file_uploads.UploadKind.ACTIVITY,
                upload_dir=work_dir,
                filename=f"{safe_stem}.fit",
            )
        except core_exceptions.DomainError as err:
            logger.warning(
                "Wahoo FIT file failed upload validation",
                exc_info=err,
                extra=core_logger.context(user_id=user_id, workout_id=workout_id, error_type=type(err).__name__),
            )
            return []

        with core_database.SessionLocal() as db:
            parsed = activity_ingestion_integration.ingest_activity_file(
                user_id=user_id,
                file_path=file_path,
                db=db,
                source=activity_ingestion_contracts.UploadSource(activity_name=activity_name),
            )
        return parsed or []


def fetch_window(
    user_id: uuid.UUID,
    window_start: datetime,
    window_end: datetime,
) -> list[activity_schema.ActivityRead] | None:
    """Fetch and ingest a user's Wahoo workouts recorded in ``[window_start, window_end]``.

    Synchronous and session-less: opens short ``SessionLocal`` blocks only for
    database reads and writes, never holding a transaction across HTTP calls.

    Args:
        user_id: The owning user's UUID.
        window_start: Inclusive start of the window.
        window_end: Inclusive end of the window.

    Returns:
        The stored activities, or ``None`` when Wahoo is not linked or nothing new was stored.

    Raises:
        TooManyRequestsError: When Wahoo rate limits the sync so the job can be deferred.
        Exception: The first workout failure after the rest of the window has been attempted.
    """
    with core_database.SessionLocal() as db:
        connection = wahoo_crud.get_connection_by_user_id(user_id, db)

    if connection is None or connection.access_token is None:
        return None

    token_pair = _ensure_fresh_access_token(user_id, connection)
    if token_pair is None:
        return None
    access_token, encrypted_refresh_token = token_pair

    start_utc = _to_utc(window_start)
    end_utc = _to_utc(window_end)

    logger.info(
        "Started Wahoo activities processing for date range",
        extra=core_logger.context(user_id=user_id, start_date=start_utc.date(), end_date=end_utc.date()),
    )

    try:
        workouts = _fetch_workouts_in_window(access_token, start_utc, end_utc)
    except wahoo_client_service.WahooTokenRevokedError:
        _clear_revoked_tokens(user_id, encrypted_refresh_token)
        return None

    stored_groups = activity_ingestion_integration.run_provider_window(
        workouts,
        lambda workout: _download_and_ingest_workout(workout, user_id, encrypted_refresh_token),
        provider=wahoo_constants.PROVIDER_NAME,
        user_id=user_id,
        describe=lambda workout: {"workout_id": workout.get("id")},
        propagate=(core_exceptions.TooManyRequestsError,),
    )
    parsed_activities = [activity for group in stored_groups for activity in group]

    with core_database.SessionLocal() as db:
        wahoo_crud.update_last_synced_at(user_id, datetime.now(UTC), db)
        db.commit()

    logger.info(
        "Wahoo activities processed",
        extra=core_logger.context(user_id=user_id, count=len(parsed_activities)),
    )
    return parsed_activities if parsed_activities else None
