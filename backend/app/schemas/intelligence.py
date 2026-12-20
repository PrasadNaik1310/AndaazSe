"""Request/response schemas for cues, calibration and recipes (API Contract v1.0, 4.5-4.9)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_serializer


class _Quantity(BaseModel):
    """Quantities are DECIMAL internally and JSON numbers on the wire (never strings)."""

    @field_serializer("quantity", check_fields=False)
    def _quantity_number(self, value: Decimal | None):
        if value is None:
            return None
        normalized = Decimal(value).normalize()
        return int(normalized) if normalized == normalized.to_integral() else float(normalized)


class CueOut(BaseModel):
    cue_id: uuid.UUID
    phrase: str
    phrase_key: str
    category: str
    ingredient: str | None
    context: str | None
    status: str
    transcript_segment_id: uuid.UUID
    calibration_version_id: uuid.UUID | None
    start_ms: int
    end_ms: int
    confidence: float = Field(
        description=(
            "Confidence in deterministic cue matching; 1.0 is a direct rule match, "
            "not an LLM probability."
        )
    )


class CueDetectionOut(BaseModel):
    recording_id: uuid.UUID
    detected: bool
    message: str
    cues: list[CueOut]


class CueDetailOut(CueOut):
    original_text: str
    start_ms: int
    end_ms: int


class CalibrationIn(BaseModel):
    ingredient: str = Field(min_length=1)
    quantity: Decimal | None = Field(default=None, ge=0)
    unit: str | None = None
    context_key: str | None = None


class CalibrationOut(_Quantity):
    calibration_rule_id: uuid.UUID
    calibration_version_id: uuid.UUID
    version: int
    quantity: Decimal | None
    unit: str | None
    status: str


class CalibrationVersionIn(BaseModel):
    quantity: Decimal | None = Field(default=None, ge=0)
    unit: str | None = None
    expected_current_version: int | None
    confirm_update: bool


class CalibrationVersionOut(_Quantity):
    calibration_rule_id: uuid.UUID
    calibration_version_id: uuid.UUID
    version: int
    quantity: Decimal | None
    unit: str | None
    is_current: bool
    created_at: datetime | None = None


class CalibrationRuleOut(_Quantity):
    calibration_rule_id: uuid.UUID
    phrase_key: str
    ingredient_key: str
    context_key: str | None
    calibration_version_id: uuid.UUID
    version: int
    quantity: Decimal | None
    unit: str | None


class SpeakerCalibrationsOut(BaseModel):
    speaker_id: uuid.UUID
    rules: list[CalibrationRuleOut]


class RecipeAcceptedOut(BaseModel):
    recipe_id: uuid.UUID
    job_id: uuid.UUID | None
    status: str


class IngredientOut(_Quantity):
    ingredient: str
    quantity: Decimal | None
    unit: str | None
    calibration_status: str
    calibration_version_id: uuid.UUID | None


class IngredientsOut(BaseModel):
    items: list[IngredientOut]


class EvidenceOut(BaseModel):
    transcript_segment_id: uuid.UUID
    clip_start_ms: int
    clip_end_ms: int
    original_text: str


class StepOut(BaseModel):
    step_id: uuid.UUID
    step_number: int
    instruction: str
    visual_checkpoint: str | None
    evidence: list[EvidenceOut]


class StepsOut(BaseModel):
    items: list[StepOut]


class RecipeOut(BaseModel):
    recipe_id: uuid.UUID
    recording_id: uuid.UUID
    title: str
    status: str
    created_at: datetime | None
    ingredients: list[IngredientOut]
    steps: list[StepOut]


class CookingModeStepOut(BaseModel):
    step_id: uuid.UUID
    position: int
    total_steps: int
    instruction: str
    visual_checkpoint: str | None
    dadi_said: list[EvidenceOut]
    amounts: list[IngredientOut]


class CookingModeOut(BaseModel):
    recipe_id: uuid.UUID
    title: str
    steps: list[CookingModeStepOut]


class StepEvidenceOut(BaseModel):
    step_id: uuid.UUID
    recording_id: uuid.UUID
    evidence: list[EvidenceOut]
