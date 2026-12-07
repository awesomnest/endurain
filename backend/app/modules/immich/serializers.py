"""Serializers converting Immich ORM rows and records to API response models."""

import modules.immich.constants as immich_constants
import modules.immich.contracts as immich_contracts
import modules.immich.models as immich_models
import modules.immich.schema as immich_schema


def to_record(row: immich_models.ImmichConnection) -> immich_contracts.ImmichConnectionRecord:
    """Convert an ``ImmichConnection`` ORM row to a detached record.

    Args:
        row: Loaded SQLAlchemy ``ImmichConnection`` instance.

    Returns:
        Frozen ``ImmichConnectionRecord`` DTO.
    """
    return immich_contracts.ImmichConnectionRecord(
        id=row.id,
        user_id=row.user_id,
        server_url=row.server_url,
        api_key=row.api_key,
        enabled=row.enabled,
        time_buffer_minutes=row.time_buffer_minutes,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_config_read(record: immich_contracts.ImmichConnectionRecord | None) -> immich_schema.ImmichConfigRead:
    """Convert an optional stored Immich connection record to its public config schema.

    Never returns raw or decrypted API keys.

    Args:
        record: The user's stored connection record, or ``None`` when unconfigured.

    Returns:
        Public ``ImmichConfigRead`` response model.
    """
    if record is None:
        return immich_schema.ImmichConfigRead(
            configured=False,
            enabled=False,
            server_url=None,
            time_buffer_minutes=immich_constants.DEFAULT_TIME_BUFFER_MINUTES,
            has_api_key=False,
        )
    return immich_schema.ImmichConfigRead(
        configured=True,
        enabled=record.enabled,
        server_url=record.server_url,
        time_buffer_minutes=record.time_buffer_minutes,
        has_api_key=bool(record.api_key),
    )
