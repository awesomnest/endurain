"""Persistence operations for the ``immich_connections`` table.

Every SQL statement against ``immich_connections`` lives here. Functions stage
changes with ``db.flush()`` and never commit or roll back; the calling service
owns the transaction boundary.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

import core.cryptography as core_cryptography
import core.exceptions as core_exceptions
import core.key_rotation as core_key_rotation
import modules.immich.contracts as immich_contracts
import modules.immich.models as immich_models
import modules.immich.serializers as immich_serializers


def get_connection_by_user_id(user_id: uuid.UUID, db: Session) -> immich_contracts.ImmichConnectionRecord | None:
    """Return the user's stored Immich connection record, if one exists.

    Args:
        user_id: The owning user's UUID.
        db: SQLAlchemy database session.

    Returns:
        The detached connection record, or ``None`` when none exists.
    """
    stmt = select(immich_models.ImmichConnection).where(immich_models.ImmichConnection.user_id == user_id)
    row = db.execute(stmt).scalar_one_or_none()
    return immich_serializers.to_record(row) if row is not None else None


def upsert_connection(
    user_id: uuid.UUID,
    server_url: str,
    api_key: str | None,
    enabled: bool,
    time_buffer_minutes: int,
    db: Session,
) -> immich_contracts.ImmichConnectionRecord:
    """Create or update a user's Immich connection with Fernet-encrypted API key (flushed, not committed).

    Args:
        user_id: The owning user's UUID.
        server_url: Validated Immich server base URL without trailing slash.
        api_key: Plaintext Immich API key; required on initial creation, optional on update to preserve existing key.
        enabled: Whether automatic activity photo lookup is enabled.
        time_buffer_minutes: Window padding before and after an activity in minutes.
        db: SQLAlchemy database session.

    Returns:
        The stored connection record.

    Raises:
        InvalidInputError: When creating a new connection without supplying ``api_key``.
    """
    stmt = select(immich_models.ImmichConnection).where(immich_models.ImmichConnection.user_id == user_id)
    row = db.execute(stmt).scalar_one_or_none()

    if row is None:
        if not api_key:
            raise core_exceptions.InvalidInputError("Immich API key is required on first configuration")
        row = immich_models.ImmichConnection(
            user_id=user_id,
            server_url=server_url,
            api_key=core_cryptography.encrypt_token_fernet(api_key),
            enabled=enabled,
            time_buffer_minutes=time_buffer_minutes,
        )
        db.add(row)
    else:
        row.server_url = server_url
        if api_key:
            row.api_key = core_cryptography.encrypt_token_fernet(api_key)
        row.enabled = enabled
        row.time_buffer_minutes = time_buffer_minutes

    db.flush()
    db.refresh(row)
    return immich_serializers.to_record(row)


def delete_connection(user_id: uuid.UUID, db: Session) -> bool:
    """Delete a user's Immich connection row if present (flushed, not committed).

    Args:
        user_id: The owning user's UUID.
        db: SQLAlchemy database session.

    Returns:
        ``True`` if a row was deleted, ``False`` if no connection existed.
    """
    stmt = select(immich_models.ImmichConnection).where(immich_models.ImmichConnection.user_id == user_id)
    row = db.execute(stmt).scalar_one_or_none()
    if row is None:
        return False
    db.delete(row)
    db.flush()
    return True


def stage_reencrypt_batch(
    after_id: uuid.UUID | None, limit: int, db: Session
) -> core_key_rotation.BatchResult[uuid.UUID]:
    """Stage re-encryption of up to ``limit`` Immich connection rows after ``after_id`` (flushed, not committed).

    Args:
        after_id: Keyset cursor; only rows with a greater ``id`` are inspected.
        limit: Maximum number of rows to process in this batch.
        db: SQLAlchemy database session.

    Returns:
        The batch cursor and rotation counts.
    """
    model = immich_models.ImmichConnection
    return core_key_rotation.stage_reencrypt_batch(
        model,
        model.id,
        (model.api_key,),
        after_id,
        limit,
        db,
    )
