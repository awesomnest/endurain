"""Application service for Wahoo account configuration, OAuth linking, syncing, and key rotation."""

import secrets
import uuid
from datetime import date

import jasil.providers as platform_providers
import requests
from sqlalchemy.orm import Session

import core.cryptography as core_cryptography
import core.database as core_database
import core.etag as core_etag
import core.exceptions as core_exceptions
import core.key_rotation as core_key_rotation
import core.logger as core_logger
import modules.activities.activity_ingestion.integration_service as activity_ingestion_integration
import modules.activities.activity_ingestion.schema as activity_ingestion_schema
import modules.wahoo.client_service as wahoo_client_service
import modules.wahoo.constants as wahoo_constants
import modules.wahoo.crud as wahoo_crud
import modules.wahoo.oauth_state_store as wahoo_oauth_state_store
import modules.wahoo.schema as wahoo_schema
import modules.wahoo.serializers as wahoo_serializers

logger = core_logger.get_logger(__name__)


def get_status(user_id: uuid.UUID, db: Session) -> wahoo_schema.WahooStatusRead:
    """Return the public status of the user's Wahoo connection.

    Args:
        user_id: The authenticated user's UUID.
        db: SQLAlchemy database session.

    Returns:
        The public Wahoo status projection.
    """
    record = wahoo_crud.get_connection_by_user_id(user_id, db)
    return wahoo_serializers.to_status_read(record)


def set_client(
    user_id: uuid.UUID,
    credentials: wahoo_schema.WahooClientCredentials,
    db: Session,
    *,
    if_match: str,
) -> wahoo_schema.WahooStatusRead:
    """Store or update the user's encrypted Wahoo API client credentials and commit.

    Args:
        user_id: The authenticated user's UUID.
        credentials: New Wahoo client ID and secret.
        db: SQLAlchemy database session.
        if_match: ``If-Match`` precondition matching the version read from ``GET /status``.

    Returns:
        The updated Wahoo connection status.

    Raises:
        PreconditionFailedError: When ``if_match`` is stale.
    """
    with core_etag.refuse_stale_write(
        db,
        "Wahoo connection",
        lambda: wahoo_crud.get_connection_by_user_id(user_id, db) is not None,
        "Wahoo connection not found",
    ):
        record = wahoo_crud.upsert_client_credentials(
            user_id,
            credentials.client_id,
            credentials.client_secret.get_secret_value(),
            db,
            if_match=if_match,
        )
        db.commit()
    logger.info("Wahoo client credentials stored", extra=core_logger.context(user_id=user_id))
    return wahoo_serializers.to_status_read(record)


def begin_state(
    user_id: uuid.UUID,
    body: wahoo_schema.WahooStateRequest,
    oauth_states: wahoo_oauth_state_store.WahooOAuthStateStore,
    db: Session,
) -> wahoo_schema.WahooStateResponse:
    """Issue a one-time OAuth state and build the Wahoo authorization URL.

    Args:
        user_id: The authenticated user's UUID.
        body: Request carrying ``redirect_uri``.
        oauth_states: Platform-backed one-time OAuth state store.
        db: SQLAlchemy database session.

    Returns:
        The issued one-time ``state`` and full Wahoo ``authorize_url``.

    Raises:
        DependencyFailedError: When the user has not configured Wahoo client credentials.
    """
    record = wahoo_crud.get_connection_by_user_id(user_id, db)
    if record is None or record.client_id is None or record.client_secret is None:
        raise core_exceptions.DependencyFailedError("Wahoo client credentials must be configured before linking.")

    client_id = core_cryptography.decrypt_token_fernet(record.client_id)
    raw_state = secrets.token_urlsafe(wahoo_constants.OAUTH_STATE_BYTES)
    state = f"{wahoo_constants.MOBILE_HANDOFF_STATE_PREFIX}{raw_state}" if body.mobile_handoff else raw_state
    oauth_states.begin(user_id, state)
    authorize_url = wahoo_client_service.build_authorize_url(client_id, body.redirect_uri, state)
    logger.debug("Wahoo OAuth state issued", extra=core_logger.context(user_id=user_id))
    return wahoo_schema.WahooStateResponse(state=state, authorize_url=authorize_url)


def link_account(
    user_id: uuid.UUID,
    body: wahoo_schema.WahooLinkRequest,
    oauth_states: wahoo_oauth_state_store.WahooOAuthStateStore,
    db: Session,
) -> wahoo_schema.WahooStatusRead:
    """Consume OAuth state, exchange the authorization code outside DB transactions, and persist tokens.

    Args:
        user_id: The authenticated user's UUID.
        body: OAuth callback payload carrying ``code``, ``state``, and ``redirect_uri``.
        oauth_states: Platform-backed one-time OAuth state store.
        db: SQLAlchemy database session.

    Returns:
        The updated Wahoo connection status.

    Raises:
        InvalidInputError: When the OAuth state is invalid or expired.
        DependencyFailedError: When client credentials are missing or Wahoo rejects the code.
    """
    if not oauth_states.consume(user_id, body.state):
        raise core_exceptions.InvalidInputError("Invalid or expired Wahoo OAuth state.")

    record = wahoo_crud.get_connection_by_user_id(user_id, db)
    if record is None or record.client_id is None or record.client_secret is None:
        raise core_exceptions.DependencyFailedError("Wahoo client credentials must be configured before linking.")

    client_id = core_cryptography.decrypt_token_fernet(record.client_id)
    client_secret = core_cryptography.decrypt_token_fernet(record.client_secret)

    # End the read transaction so no DB connection or lock is held across external HTTP calls.
    db.rollback()

    tokens = wahoo_client_service.exchange_code(client_id, client_secret, body.code, body.redirect_uri)
    profile = wahoo_client_service.get_authenticated_user(tokens.access_token)

    updated = wahoo_crud.store_tokens(
        user_id,
        tokens.access_token,
        tokens.refresh_token,
        tokens.expires_at,
        profile.wahoo_user_id,
        db,
    )
    db.commit()
    logger.info(
        "Wahoo account linked",
        extra=core_logger.context(user_id=user_id, wahoo_user_id=profile.wahoo_user_id),
    )
    return wahoo_serializers.to_status_read(updated)


def request_activities_sync(
    user_id: uuid.UUID,
    start_date: date,
    end_date: date,
    storage: platform_providers.StorageProvider,
    db: Session,
) -> activity_ingestion_schema.ActivityIngestionJobRead:
    """Queue a Wahoo activity range sync through the shared activity ingestion pipeline.

    Args:
        user_id: The authenticated user's UUID.
        start_date: Inclusive first day of the range.
        end_date: Inclusive last day of the range.
        storage: Active platform blob storage provider.
        db: SQLAlchemy database session.

    Returns:
        The accepted background ingestion job.
    """
    return activity_ingestion_integration.request_range_sync(
        wahoo_constants.PROVIDER_NAME,
        user_id,
        start_date,
        end_date,
        storage,
        db,
    )


def unlink_account(user_id: uuid.UUID, db: Session) -> None:
    """Revoke Wahoo permissions best-effort and clear stored OAuth tokens.

    Client credentials are kept so re-linking does not require re-entering them.

    Args:
        user_id: The authenticated user's UUID.
        db: SQLAlchemy database session.
    """
    record = wahoo_crud.get_connection_by_user_id(user_id, db)
    plaintext_access_token: str | None = None
    if record is not None and record.access_token is not None:
        try:
            plaintext_access_token = core_cryptography.decrypt_token_fernet(record.access_token)
        except core_exceptions.CryptographyError as err:
            logger.warning(
                "Could not decrypt Wahoo access token during unlink; clearing local tokens anyway",
                exc_info=err,
                extra=core_logger.context(user_id=user_id),
            )

    # Release any read transaction before calling Wahoo.
    db.rollback()

    if plaintext_access_token is not None:
        try:
            wahoo_client_service.revoke_permissions(plaintext_access_token)
        except (requests.RequestException, core_exceptions.DomainError) as err:
            logger.warning(
                "Wahoo permission revocation failed; clearing local tokens anyway",
                exc_info=err,
                extra=core_logger.context(user_id=user_id),
            )

    cleared = wahoo_crud.clear_tokens(user_id, db)
    db.commit()
    logger.info("Wahoo account unlinked", extra=core_logger.context(user_id=user_id, cleared=cleared))


def linked_user_ids(after_id: uuid.UUID | None, limit: int) -> list[uuid.UUID]:
    """Return one ascending keyset page of user IDs with an active Wahoo link.

    Args:
        after_id: Keyset cursor; returns only IDs strictly greater than this, or starts from the first user.
        limit: Maximum number of user IDs to return.

    Returns:
        Ascending list of linked user UUIDs.
    """
    with core_database.SessionLocal() as db:
        return wahoo_crud.list_linked_user_ids(after_id, limit, db)


def reencrypt_stored_secrets(db: Session) -> None:
    """Re-encrypt stored Wahoo secrets under the primary ``FERNET_KEY`` in bounded batches.

    Args:
        db: SQLAlchemy database session.
    """
    core_key_rotation.reencrypt_in_batches(
        "wahoo",
        lambda after_id, limit: wahoo_crud.stage_reencrypt_batch(after_id, limit, db),
        db,
    )
