"""Application service for direct Wear OS batch health synchronization."""

import uuid
from datetime import date, timedelta

from sqlalchemy.orm import Session

import core.logger as core_logger
import modules.health.health_sleep.integration_service as health_sleep_integration
import modules.health.health_sleep.schema as health_sleep_schema
import modules.health.health_steps.integration_service as health_steps_integration
import modules.health.health_steps.schema as health_steps_schema
import modules.health.health_sync.schema as health_sync_schema
import modules.health.health_water.integration_service as health_water_integration
import modules.health.health_water.schema as health_water_schema
import modules.health.health_weight.integration_service as health_weight_integration
import modules.health.health_weight.schema as health_weight_schema
import modules.users.users.integration_service as users_integration

logger = core_logger.get_logger(__name__)


def _source_value(source: object) -> str:
    """Return the normalized string value of an enum or string record source."""
    return str(source.value) if hasattr(source, "value") else str(source)


def _is_too_far_in_future(record_date: date, max_allowed_date: date) -> bool:
    """Allow up to +1 calendar day slack for watch local-timezone vs server profile-timezone drift."""
    return record_date > max_allowed_date


def _convert_sleep_stages(
    stages: list[health_sleep_schema.HealthSleepStageWrite] | None,
) -> list[health_sleep_schema.HealthSleepStageImport] | None:
    """Convert client-validated sleep stages into import-schema stage objects."""
    if not stages:
        return None
    return [
        health_sleep_schema.HealthSleepStageImport(
            stage_type=stage.stage_type,
            start_time_gmt=stage.start_time_gmt,
            end_time_gmt=stage.end_time_gmt,
            duration_seconds=stage.duration_seconds,
        )
        for stage in stages
    ]


def _normalize_sleep_import(
    item: health_sync_schema.HealthSyncSleepItem,
) -> health_sleep_schema.HealthSleepImport:
    """Build a scored ``HealthSleepImport`` tagged with ``source = wear_os``."""
    deep = item.deep_sleep_seconds
    light = item.light_sleep_seconds
    rem = item.rem_sleep_seconds
    total = item.total_sleep_seconds
    if total is not None and any(s is not None for s in (deep, light, rem)):
        stage_sum = (deep or 0) + (light or 0) + (rem or 0)
        if stage_sum > total:
            total = stage_sum

    record = health_sleep_schema.HealthSleepImport(
        date=item.date,
        sleep_start_time_gmt=item.sleep_start_time_gmt,
        sleep_end_time_gmt=item.sleep_end_time_gmt,
        sleep_start_time_local=item.sleep_start_time_local,
        sleep_end_time_local=item.sleep_end_time_local,
        total_sleep_seconds=total,
        nap_time_seconds=item.nap_time_seconds,
        unmeasurable_sleep_seconds=item.unmeasurable_sleep_seconds,
        deep_sleep_seconds=deep,
        light_sleep_seconds=light,
        rem_sleep_seconds=rem,
        awake_sleep_seconds=item.awake_sleep_seconds,
        avg_heart_rate=item.avg_heart_rate,
        min_heart_rate=item.min_heart_rate,
        max_heart_rate=item.max_heart_rate,
        avg_spo2_percent=item.avg_spo2_percent,
        lowest_spo2_percent=item.lowest_spo2_percent,
        highest_spo2_percent=item.highest_spo2_percent,
        avg_respiration=item.avg_respiration,
        lowest_respiration=item.lowest_respiration,
        highest_respiration=item.highest_respiration,
        avg_stress_level=item.avg_stress_level,
        awake_count=item.awake_count,
        restless_moments_count=item.restless_moments_count,
        resting_heart_rate=item.resting_heart_rate,
        avg_skin_temp_deviation=item.avg_skin_temp_deviation,
        avg_sleep_stress=item.avg_sleep_stress,
        sleep_stages=_convert_sleep_stages(item.sleep_stages),
        source=health_sleep_schema.Source.WEAR_OS,
    )
    health_sleep_integration.score_health_sleep(record)
    return record


def sync_health_batch(
    user_id: uuid.UUID,
    payload: health_sync_schema.HealthSyncBatchRequest,
    db: Session,
) -> health_sync_schema.HealthSyncBatchResponse:
    """Idempotently upsert a batch of Wear OS health records for ``user_id`` and commit.

    Manual and Garmin records are preserved unless ``payload.overwrite_other_sources`` is true.
    Same-day Wear OS step updates keep ``max(existing.steps, incoming.steps)`` so out-of-order
    watch syncs never regress a day's step count.
    """
    max_allowed_date = users_integration.local_today(user_id, db) + timedelta(days=1)
    overwrite = payload.overwrite_other_sources

    steps_synced = 0
    sleep_synced = 0
    weight_synced = 0
    water_synced = 0
    skipped = 0

    for step_item in payload.steps:
        if _is_too_far_in_future(step_item.date, max_allowed_date):
            skipped += 1
            continue
        day_str = step_item.date.isoformat()
        existing_steps = health_steps_integration.get_health_steps_by_date(user_id, day_str, db)
        if (
            existing_steps is not None
            and not overwrite
            and _source_value(existing_steps.source) != health_steps_schema.Source.WEAR_OS.value
        ):
            skipped += 1
            continue
        effective_steps = step_item.steps
        if (
            existing_steps is not None
            and _source_value(existing_steps.source) == health_steps_schema.Source.WEAR_OS.value
            and existing_steps.steps is not None
        ):
            effective_steps = max(existing_steps.steps, step_item.steps)
        health_steps_integration.upsert_health_steps(
            user_id,
            health_steps_schema.HealthStepsImport(
                date=step_item.date,
                steps=effective_steps,
                source=health_steps_schema.Source.WEAR_OS,
            ),
            db,
        )
        steps_synced += 1

    for sleep_item in payload.sleep:
        if sleep_item.date is None or _is_too_far_in_future(sleep_item.date, max_allowed_date):
            skipped += 1
            continue
        day_str = sleep_item.date.isoformat()
        existing_sleep = health_sleep_integration.get_health_sleep_by_date(user_id, day_str, db)
        if (
            existing_sleep is not None
            and not overwrite
            and _source_value(existing_sleep.source) != health_sleep_schema.Source.WEAR_OS.value
        ):
            skipped += 1
            continue
        health_sleep_integration.upsert_health_sleep(user_id, _normalize_sleep_import(sleep_item), db)
        sleep_synced += 1

    for weight_item in payload.weight:
        if _is_too_far_in_future(weight_item.date, max_allowed_date):
            skipped += 1
            continue
        day_str = weight_item.date.isoformat()
        existing_weight = health_weight_integration.get_health_weight_by_date(user_id, day_str, db)
        if (
            existing_weight is not None
            and not overwrite
            and _source_value(existing_weight.source) != health_weight_schema.Source.WEAR_OS.value
        ):
            skipped += 1
            continue
        health_weight_integration.upsert_health_weight(
            user_id,
            health_weight_schema.HealthWeightImport(
                date=weight_item.date,
                weight_kg=weight_item.weight_kg,
                bmi=weight_item.bmi,
                body_fat_percent=weight_item.body_fat_percent,
                body_water_percent=weight_item.body_water_percent,
                bone_mass_kg=weight_item.bone_mass_kg,
                muscle_mass_kg=weight_item.muscle_mass_kg,
                source=health_weight_schema.Source.WEAR_OS,
            ),
            db,
        )
        weight_synced += 1

    for water_item in payload.water:
        if _is_too_far_in_future(water_item.date, max_allowed_date):
            skipped += 1
            continue
        day_str = water_item.date.isoformat()
        existing_water = health_water_integration.get_health_water_by_date(user_id, day_str, db)
        if (
            existing_water is not None
            and not overwrite
            and _source_value(existing_water.source) != health_water_schema.Source.WEAR_OS.value
        ):
            skipped += 1
            continue
        health_water_integration.upsert_health_water(
            user_id,
            health_water_schema.HealthWaterImport(
                date=water_item.date,
                amount_ml=water_item.amount_ml,
                source=health_water_schema.Source.WEAR_OS,
            ),
            db,
        )
        water_synced += 1

    db.commit()
    logger.info(
        "Synced Wear OS health batch",
        extra=core_logger.context(
            user_id=user_id,
            steps_synced=steps_synced,
            sleep_synced=sleep_synced,
            weight_synced=weight_synced,
            water_synced=water_synced,
            skipped=skipped,
        ),
    )
    return health_sync_schema.HealthSyncBatchResponse(
        steps_synced=steps_synced,
        sleep_synced=sleep_synced,
        weight_synced=weight_synced,
        water_synced=water_synced,
        skipped=skipped,
    )
