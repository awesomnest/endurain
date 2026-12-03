"""Persistence operations for the ``wahoo_connections`` table.

Every SQL statement against ``wahoo_connections`` lives here. Functions stage
changes with ``db.flush()`` and never commit or roll back; the calling service
owns the transaction boundary.
"""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

import core.cryptography as core_cryptography
import core.etag as core_etag
import core.exceptions as core_exceptions
import core.key_rotation as core_key_rotation
import modules.wahoo.contracts as wahoo_contracts
import modules.wahoo.models as wahoo_models
import modules.wahoo.serializers as wahoo_serializers


def get_connection_by_user_id(user_id: uuid.UUID, db: Session) -> wahoo_contracts.WahooConnectionRecord | None:
    """Return the user's stored Wahoo connection record, if one exists.

    Args:
        user_id: The owning user's UUID.
        db: SQLAlchemy database session.

    Returns:
        The detached connection record, or ``None`` when none exists.
    """
    stmt = select(wahoo_models.WahooConnection).where(wahoo_models.WahooConnection.user_id == user_id)
    row = db.execute(stmt).scalar_one_or_none()
    return wahoo_serializers.to_record(row) if row is not None else None


def upsert_client_credentials(
    user_id: uuid.UUID,
    client_id: str,
    client_secret: str,
    db: Session,
    *,
    if_match: str,
) -> wahoo_contracts.WahooConnectionRecord:
    """Create or update a user's encrypted Wahoo OAuth client credentials (flushed, not committed).

    Args:
        user_id: The owning user's UUID.
        client_id: Plaintext Wahoo API client ID.
        client_secret: Plaintext Wahoo API client secret.
        db: SQLAlchemy database session.
        if_match: Required ``If-Match`` precondition matched against the current version (``0`` before creation).

    Returns:
        The updated connection record.

    Raises:
        PreconditionFailedError: When ``if_match`` does not match the stored version.
    """
    stmt = select(wahoo_models.WahooConnection).where(wahoo_models.WahooConnection.user_id == user_id)
    row = db.execute(stmt).scalar_one_or_none()
    current_version = row.version if row is not None else 0
    core_etag.require_if_match(if_match, current_version, "Wahoo connection")

    encrypted_id = core_cryptography.encrypt_token_fernet(client_id)
    encrypted_secret = core_cryptography.encrypt_token_fernet(client_secret)

    if row is None:
        row = wahoo_models.WahooConnection(
            user_id=user_id,
            client_id=encrypted_id,
            client_secret=encrypted_secret,
        )
        db.add(row)
    else:
        row.client_id = encrypted_id
        row.client_secret = encrypted_secret

    db.flush()
    db.refresh(row)
    return wahoo_serializers.to_record(row)


def store_tokens(
    user_id: uuid.UUID,
    access_token: str,
    refresh_token: str | None,
    expires_at: datetime,
    wahoo_user_id: str | None,
    db: Session,
) -> wahoo_contracts.WahooConnectionRecord:
    """Store encrypted Wahoo OAuth tokens after an authorization-code exchange (flushed, not committed).

    Args:
        user_id: The owning user's UUID.
        access_token: Plaintext OAuth access token.
        refresh_token: Plaintext OAuth refresh token, or ``None`` if omitted.
        expires_at: UTC expiration timestamp of the access token.
        wahoo_user_id: Linked Wahoo athlete identifier, if fetched.
        db: SQLAlchemy database session.

    Returns:
        The updated connection record.

    Raises:
        NotFoundError: When the user has no Wahoo connection row.
    """
    stmt = select(wahoo_models.WahooConnection).where(wahoo_models.WahooConnection.user_id == user_id)
    row = db.execute(stmt).scalar_one_or_none()
    if row is None:
        raise core_exceptions.NotFoundError("Wahoo client credentials are not configured")

    row.access_token = core_cryptography.encrypt_token_fernet(access_token)
    row.refresh_token = core_cryptography.encrypt_token_fernet(refresh_token)
    row.token_expires_at = expires_at
    row.wahoo_user_id = wahoo_user_id

    db.flush()
    db.refresh(row)
    return wahoo_serializers.to_record(row)


def replace_tokens_if_refresh_token(
    user_id: uuid.UUID,
    expected_refresh_token: str,
    new_access_token: str,
    new_refresh_token: str | None,
    expires_at: datetime,
    db: Session,
) -> bool:
    """Atomically store rotated Wahoo tokens only while the stored refresh token still matches.

    Wahoo refresh tokens are single-use. The row is locked with ``SELECT ... FOR UPDATE`` and
    compared by decrypted value via :func:`core.cryptography.same_secret`, so a Fernet key
    rotation does not look like a token change and a concurrent refresh or relink is never
    clobbered.

    Args:
        user_id: The owning user's UUID.
        expected_refresh_token: The stored (encrypted) refresh token used to obtain the new tokens.
        new_access_token: Plaintext refreshed access token.
        new_refresh_token: Plaintext rotated refresh token (keeps existing if ``None``).
        expires_at: UTC expiration timestamp of the refreshed access token.
        db: SQLAlchemy database session.

    Returns:
        ``True`` when the tokens were updated, ``False`` when the row is missing or the stored
        refresh token has changed.
    """
    stmt = select(wahoo_models.WahooConnection).where(wahoo_models.WahooConnection.user_id == user_id).with_for_update()
    row = db.execute(stmt).scalar_one_or_none()
    if row is None or not core_cryptography.same_secret(row.refresh_token, expected_refresh_token):
        return False

    row.access_token = core_cryptography.encrypt_token_fernet(new_access_token)
    if new_refresh_token is not None:
        row.refresh_token = core_cryptography.encrypt_token_fernet(new_refresh_token)
    row.token_expires_at = expires_at

    db.flush()
    return True


def clear_tokens(user_id: uuid.UUID, db: Session) -> bool:
    """Clear stored Wahoo OAuth tokens while preserving client credentials (flushed, not committed).

    Args:
        user_id: The owning user's UUID.
        db: SQLAlchemy database session.

    Returns:
        ``True`` when a connection row existed and was cleared, ``False`` otherwise.
    """
    stmt = select(wahoo_models.WahooConnection).where(wahoo_models.WahooConnection.user_id == user_id)
    row = db.execute(stmt).scalar_one_or_none()
    if row is None:
        return False

    row.access_token = None
    row.refresh_token = None
    row.token_expires_at = None
    row.wahoo_user_id = None

    db.flush()
    return True


def clear_tokens_if_refresh_token(user_id: uuid.UUID, expected_refresh_token: str, db: Session) -> bool:
    """Atomically clear Wahoo tokens only while the stored refresh token matches ``expected_refresh_token``.

    Used when Wahoo answers 401/revoked during a background sync so a user who relinked
    concurrently does not have their new tokens wiped.

    Args:
        user_id: The owning user's UUID.
        expected_refresh_token: The stored (encrypted) refresh token that was rejected.
        db: SQLAlchemy database session.

    Returns:
        ``True`` when the tokens were cleared, ``False`` when the row is missing or already changed.
    """
    stmt = select(wahoo_models.WahooConnection).where(wahoo_models.WahooConnection.user_id == user_id).with_for_update()
    row = db.execute(stmt).scalar_one_or_none()
    if row is None or not core_cryptography.same_secret(row.refresh_token, expected_refresh_token):
        return False

    row.access_token = None
    row.refresh_token = None
    row.token_expires_at = None
    row.wahoo_user_id = None

    db.flush()
    return True


def update_last_synced_at(user_id: uuid.UUID, synced_at: datetime, db: Session) -> None:
    """Record the timestamp of the latest successful workout window sync (flushed, not committed).

    Args:
        user_id: The owning user's UUID.
        synced_at: UTC timestamp of the sync completion.
        db: SQLAlchemy database session.
    """
    stmt = select(wahoo_models.WahooConnection).where(wahoo_models.WahooConnection.user_id == user_id)
    row = db.execute(stmt).scalar_one_or_none()
    if row is None:
        return

    row.last_synced_at = synced_at
    db.flush()


def list_linked_user_ids(after_id: uuid.UUID | None, limit: int, db: Session) -> list[uuid.UUID]:
    """List user IDs with an active Wahoo access token, ascending, a page at a time.

    Args:
        after_id: Keyset cursor; returns only IDs strictly greater than this, or starts from the
            beginning when ``None``.
        limit: Maximum number of user IDs to return.
        db: SQLAlchemy database session.

    Returns:
        User IDs with a stored Wahoo access token, ordered ascending.
    """
    stmt = (
        select(wahoo_models.WahooConnection.user_id)
        .where(wahoo_models.WahooConnection.access_token.is_not(None))
        .order_by(wahoo_models.WahooConnection.user_id)
        .limit(limit)
    )
    if after_id is not None:
        stmt = stmt.where(wahoo_models.WahooConnection.user_id > after_id)
    return list(db.scalars(stmt).all())


def stage_reencrypt_batch(
    after_id: uuid.UUID | None, limit: int, db: Session
) -> core_key_rotation.BatchResult[uuid.UUID]:
    """Stage re-encryption of up to ``limit`` Wahoo connection rows after ``after_id`` (flushed, not committed).

    Args:
        after_id: Keyset cursor; only rows with a greater ``id`` are inspected.
        limit: Maximum number of rows to process in this batch.
        db: SQLAlchemy database session.

    Returns:
        The batch cursor and rotation counts.
    """
    model = wahoo_models.WahooConnection
    return core_key_rotation.stage_reencrypt_batch(
        model,
        model.id,
        (
            model.client_id,
            model.client_secret,
            model.access_token,
            model.refresh_token,
        ),
        after_id,
        limit,
        db,
    )
