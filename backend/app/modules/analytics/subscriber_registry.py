"""Subscriber registration and reconciliation declarations for the analytics module."""

from jasil.jobs.reconciliation import DurableSubscriberNet
from jasil.jobs.registry import JobHandlerRegistry
from jasil.providers import EventBusProvider

import modules.analytics.subscribers as analytics_subscribers


def register_bus_subscribers(events: EventBusProvider) -> None:
    """Register analytics event-bus subscribers.

    Args:
        events: The event bus to subscribe on.
    """
    analytics_subscribers.register_bus_subscribers(events)


def register_durable_handlers(registry: JobHandlerRegistry) -> None:
    """Register analytics durable job handlers.

    Args:
        registry: The durable-handler registry to register on.
    """
    analytics_subscribers.register_durable_handlers(registry)


DURABLE_SUBSCRIBER_NETS: tuple[DurableSubscriberNet, ...] = (
    DurableSubscriberNet(
        analytics_subscribers.ANALYTICS_COMPUTE_CREATED_SUBSCRIBER_ID,
        None,
        exempt_reason=(
            "Analytics are lazily computed on read when absent and fully rebuilt on demand via "
            "POST /api/v1/analytics/recompute, so a missed creation event self-heals without a scheduled sweep."
        ),
    ),
    DurableSubscriberNet(
        analytics_subscribers.ANALYTICS_COMPUTE_UPDATED_SUBSCRIBER_ID,
        None,
        exempt_reason=(
            "Analytics are idempotently recomputed on demand via POST /api/v1/analytics/recompute, "
            "which reconciles any missed activity update."
        ),
    ),
    DurableSubscriberNet(
        analytics_subscribers.ANALYTICS_CLEANUP_DELETED_SUBSCRIBER_ID,
        None,
        exempt_reason=(
            "Analytics rows reference activities.id with ON DELETE CASCADE, so database referential "
            "integrity removes orphaned rows even if the deletion event is never delivered."
        ),
    ),
)
