"""Pydantic schemas for batch Wear OS watch health synchronization."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, model_validator

import core.types as core_types
import modules.health.health_sleep.schema as health_sleep_schema
import modules.health.health_steps.schema as health_steps_schema
import modules.health.health_water.schema as health_water_schema
import modules.health.health_weight.schema as health_weight_schema

#: Maximum number of dated records accepted per metric array in one batch request.
MAX_BATCH_ITEMS_PER_METRIC = 62


class HealthSyncStepsItem(BaseModel):
    """One daily step count synced from the Wear OS watch."""

    date: core_types.RecordDate = Field(..., description="Calendar date of the steps record")
    steps: health_steps_schema.StepsCount = Field(..., description="Total steps recorded for the date")

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class HealthSyncSleepItem(health_sleep_schema.HealthSleepWrite):
    """One nightly sleep session synced from the Wear OS watch."""

    sleep_stages: list[health_sleep_schema.HealthSleepStageWrite] | None = Field(
        default=None,
        description="Optional chronologically ordered sleep stages for the hypnogram",
    )

    @model_validator(mode="after")
    def _require_date(self) -> Self:
        if self.date is None:
            raise ValueError("date is required for batch sleep sync")
        return self


class HealthSyncWeightItem(BaseModel):
    """One body-weight / body-composition reading synced in a batch."""

    date: core_types.RecordDate = Field(..., description="Calendar date of the weight measurement")
    weight_kg: health_weight_schema.WeightKg = Field(..., description="Weight in kilograms")
    bmi: StrictFloat | None = Field(default=None, ge=0, le=health_weight_schema.MAX_BMI, description="Optional BMI")
    body_fat_percent: StrictFloat | None = Field(default=None, ge=0, le=100, description="Body fat percentage (0-100)")
    body_water_percent: StrictFloat | None = Field(
        default=None, ge=0, le=100, description="Body water percentage (0-100)"
    )
    bone_mass_kg: StrictFloat | None = Field(default=None, ge=0, le=500, description="Bone mass in kilograms")
    muscle_mass_kg: StrictFloat | None = Field(default=None, ge=0, le=500, description="Muscle mass in kilograms")

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class HealthSyncWaterItem(BaseModel):
    """One daily water intake total synced in a batch."""

    date: core_types.RecordDate = Field(..., description="Calendar date of the water intake record")
    amount_ml: health_water_schema.WaterAmountMl = Field(..., description="Water consumed in milliliters")

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class HealthSyncBatchRequest(BaseModel):
    """Batch daily health payload uploaded by the Wear OS watch or phone companion."""

    overwrite_other_sources: StrictBool = Field(
        default=False,
        description="When false (default), days owned by manual or Garmin records are preserved.",
    )
    steps: list[HealthSyncStepsItem] = Field(
        default_factory=list,
        max_length=MAX_BATCH_ITEMS_PER_METRIC,
        description="Daily step totals to upsert.",
    )
    sleep: list[HealthSyncSleepItem] = Field(
        default_factory=list,
        max_length=MAX_BATCH_ITEMS_PER_METRIC,
        description="Nightly sleep sessions to upsert and auto-score.",
    )
    weight: list[HealthSyncWeightItem] = Field(
        default_factory=list,
        max_length=MAX_BATCH_ITEMS_PER_METRIC,
        description="Daily body weight readings to upsert.",
    )
    water: list[HealthSyncWaterItem] = Field(
        default_factory=list,
        max_length=MAX_BATCH_ITEMS_PER_METRIC,
        description="Daily water intake readings to upsert.",
    )

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class HealthSyncBatchResponse(BaseModel):
    """Summary counts of records written and skipped during a batch health sync."""

    steps_synced: StrictInt = Field(default=0, ge=0, description="Number of daily step records created or updated.")
    sleep_synced: StrictInt = Field(default=0, ge=0, description="Number of sleep records created or updated.")
    weight_synced: StrictInt = Field(default=0, ge=0, description="Number of weight records created or updated.")
    water_synced: StrictInt = Field(default=0, ge=0, description="Number of water records created or updated.")
    skipped: StrictInt = Field(
        default=0,
        ge=0,
        description="Number of records skipped (e.g. owned by manual/Garmin source or future-dated).",
    )

    model_config = ConfigDict(extra="forbid")
