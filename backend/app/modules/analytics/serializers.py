"""ORM-to-schema serializers for the analytics module.

``crud`` calls these helpers at its edge so ORM rows never leak into ``service`` or ``router``.
"""

import modules.analytics.models as analytics_models
import modules.analytics.schema as analytics_schema


def to_athlete_settings_read(row: analytics_models.AthleteSettings) -> analytics_schema.AthleteSettingsRead:
    """Convert an AthleteSettings ORM row into its read DTO.

    Args:
        row: The ORM row to convert.

    Returns:
        The serialized AthleteSettingsRead DTO.
    """
    return analytics_schema.AthleteSettingsRead.model_validate(row)


def to_activity_analytics_read(row: analytics_models.ActivityAnalytics) -> analytics_schema.ActivityAnalyticsRead:
    """Convert an ActivityAnalytics ORM row into its read DTO.

    Args:
        row: The ORM row to convert.

    Returns:
        The serialized ActivityAnalyticsRead DTO.
    """
    return analytics_schema.ActivityAnalyticsRead.model_validate(row)


def to_best_effort_read(row: analytics_models.BestEffort) -> analytics_schema.BestEffortRead:
    """Convert a BestEffort ORM row into its read DTO.

    Args:
        row: The ORM row to convert.

    Returns:
        The serialized BestEffortRead DTO.
    """
    return analytics_schema.BestEffortRead.model_validate(row)


def to_private_segment_read(row: analytics_models.PrivateSegment) -> analytics_schema.PrivateSegmentRead:
    """Convert a PrivateSegment ORM row into its read DTO.

    Args:
        row: The ORM row to convert.

    Returns:
        The serialized PrivateSegmentRead DTO.
    """
    return analytics_schema.PrivateSegmentRead.model_validate(row)


def to_segment_effort_read(row: analytics_models.SegmentEffort) -> analytics_schema.SegmentEffortRead:
    """Convert a SegmentEffort ORM row into its read DTO.

    Args:
        row: The ORM row to convert.

    Returns:
        The serialized SegmentEffortRead DTO.
    """
    return analytics_schema.SegmentEffortRead.model_validate(row)
