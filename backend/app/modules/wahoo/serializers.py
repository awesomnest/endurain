"""Serializers converting Wahoo ORM rows to internal records and public schemas."""

import modules.wahoo.contracts as wahoo_contracts
import modules.wahoo.models as wahoo_models
import modules.wahoo.schema as wahoo_schema


def to_record(model: wahoo_models.WahooConnection) -> wahoo_contracts.WahooConnectionRecord:
    """Convert a ``WahooConnection`` ORM row to a detached record.

    Args:
        model: The ORM instance to project.

    Returns:
        A frozen record holding the row's fields.
    """
    return wahoo_contracts.WahooConnectionRecord(
        id=model.id,
        user_id=model.user_id,
        client_id=model.client_id,
        client_secret=model.client_secret,
        access_token=model.access_token,
        refresh_token=model.refresh_token,
        token_expires_at=model.token_expires_at,
        wahoo_user_id=model.wahoo_user_id,
        last_synced_at=model.last_synced_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
        version=model.version,
    )


def to_status_read(record: wahoo_contracts.WahooConnectionRecord | None) -> wahoo_schema.WahooStatusRead:
    """Project a connection record (or ``None``) to the public status response.

    Args:
        record: The user's connection record, or ``None`` when none exists yet.

    Returns:
        The public status schema, never containing credentials or tokens.
    """
    if record is None:
        return wahoo_schema.WahooStatusRead(
            client_configured=False,
            linked=False,
            wahoo_user_id=None,
            last_synced_at=None,
            version=0,
        )
    return wahoo_schema.WahooStatusRead(
        client_configured=record.client_id is not None and record.client_secret is not None,
        linked=record.access_token is not None,
        wahoo_user_id=record.wahoo_user_id,
        last_synced_at=record.last_synced_at,
        version=record.version,
    )
