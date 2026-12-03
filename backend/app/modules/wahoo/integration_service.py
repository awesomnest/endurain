"""Cross-module surface for the Wahoo module: activity provider registration."""

import uuid

import modules.activities.activity_ingestion.integration_service as activity_ingestion_integration
import modules.wahoo.activity_service as wahoo_activity_service
import modules.wahoo.constants as wahoo_constants
import modules.wahoo.service as wahoo_service


def _linked_user_ids(after_id: uuid.UUID | None, limit: int) -> list[uuid.UUID]:
    """Return one ascending keyset page of user IDs with an active Wahoo link.

    Args:
        after_id: Return only user IDs greater than this cursor, or start from the first user.
        limit: Maximum number of user IDs to return.

    Returns:
        Ascending list of linked user UUIDs.
    """
    return wahoo_service.linked_user_ids(after_id, limit)


def register_activity_provider() -> None:
    """Register Wahoo on the shared activity-ingestion provider registry."""
    activity_ingestion_integration.register_activity_provider(
        wahoo_constants.PROVIDER_NAME,
        wahoo_activity_service.fetch_window,
        _linked_user_ids,
    )
