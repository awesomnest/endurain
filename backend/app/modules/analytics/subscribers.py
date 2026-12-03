"""Event subscribers wiring analytics computation to activity lifecycle events.

Each ``*_for_event`` core raises on failure so durable job runners retry and dead-letter.
The ``on_*`` wrappers use :func:`jasil.subscribers.best_effort` so an analytics failure on
the in-process bus never disrupts activity ingestion, editing, or deletion.
"""

import jasil.event_versioning as platform_event_versioning
from jasil.events import Event
from jasil.jobs.registry import JobHandlerRegistry
from jasil.providers import EventBusProvider
from jasil.subscribers import best_effort

import core.database as core_database
import core.logger as core_logger
import modules.activities.activity.events as activity_events
import modules.analytics.service as analytics_service

logger = core_logger.get_logger(__name__)

ANALYTICS_COMPUTE_CREATED_SUBSCRIBER_ID = "analytics.compute_on_activity_created"
ANALYTICS_COMPUTE_UPDATED_SUBSCRIBER_ID = "analytics.compute_on_activity_updated"
ANALYTICS_CLEANUP_DELETED_SUBSCRIBER_ID = "analytics.cleanup_on_activity_deleted"


def compute_analytics_for_created_event(event: Event) -> None:
    """Idempotently compute analytics for a newly created activity; raises on failure.

    Args:
        event: The ``activity.created`` event.
    """
    payload = platform_event_versioning.parse_payload(activity_events.ActivityCreatedPayload, event)
    with core_database.SessionLocal() as db:
        computed = analytics_service.compute_and_store_activity_analytics(
            payload.activity_id,
            payload.user_id,
            db,
        )
    logger.debug(
        "Handled activity.created for analytics",
        extra=core_logger.context(activity_id=payload.activity_id, computed=computed is not None),
    )


on_activity_created_compute_analytics = best_effort(compute_analytics_for_created_event)


def compute_analytics_for_updated_event(event: Event) -> None:
    """Idempotently recompute analytics after an activity is updated; raises on failure.

    Args:
        event: The ``activity.updated`` event.
    """
    payload = platform_event_versioning.parse_payload(activity_events.ActivityUpdatedPayload, event)
    if payload.user_id is None:
        logger.debug(
            "Skipping activity.updated for analytics: event carried no user_id",
            extra=core_logger.context(activity_id=payload.activity_id),
        )
        return
    with core_database.SessionLocal() as db:
        computed = analytics_service.compute_and_store_activity_analytics(
            payload.activity_id,
            payload.user_id,
            db,
        )
    logger.debug(
        "Handled activity.updated for analytics",
        extra=core_logger.context(activity_id=payload.activity_id, computed=computed is not None),
    )


on_activity_updated_compute_analytics = best_effort(compute_analytics_for_updated_event)


def cleanup_analytics_for_deleted_event(event: Event) -> None:
    """Idempotently remove stored analytics rows for a deleted activity; raises on failure.

    Args:
        event: The ``activity.deleted`` event.
    """
    payload = platform_event_versioning.parse_payload(activity_events.ActivityDeletedPayload, event)
    with core_database.SessionLocal() as db:
        analytics_service.delete_activity_analytics(payload.activity_id, db)
    logger.debug(
        "Handled activity.deleted for analytics",
        extra=core_logger.context(activity_id=payload.activity_id),
    )


on_activity_deleted_cleanup_analytics = best_effort(cleanup_analytics_for_deleted_event)


def register_bus_subscribers(events: EventBusProvider) -> None:
    """Register analytics bus subscribers for activity lifecycle events.

    Args:
        events: The event-bus provider to subscribe on.
    """
    events.subscribe(activity_events.ACTIVITY_CREATED, on_activity_created_compute_analytics)
    events.subscribe(activity_events.ACTIVITY_UPDATED, on_activity_updated_compute_analytics)
    events.subscribe(activity_events.ACTIVITY_DELETED, on_activity_deleted_cleanup_analytics)


def register_durable_handlers(registry: JobHandlerRegistry) -> None:
    """Register analytics durable job handlers for activity lifecycle events.

    Args:
        registry: The durable-subscriber registry to register on.
    """
    registry.register(
        activity_events.ACTIVITY_CREATED,
        ANALYTICS_COMPUTE_CREATED_SUBSCRIBER_ID,
        compute_analytics_for_created_event,
    )
    registry.register(
        activity_events.ACTIVITY_UPDATED,
        ANALYTICS_COMPUTE_UPDATED_SUBSCRIBER_ID,
        compute_analytics_for_updated_event,
    )
    registry.register(
        activity_events.ACTIVITY_DELETED,
        ANALYTICS_CLEANUP_DELETED_SUBSCRIBER_ID,
        cleanup_analytics_for_deleted_event,
    )
