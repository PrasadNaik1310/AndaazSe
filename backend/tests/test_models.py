from sqlalchemy import Numeric, Text

from app.db.base import Base
from app.models import (
    AmbiguityCue,
    CalibrationProfile,
    CalibrationRule,
    CalibrationVersion,
    Recipe,
    RecipeIngredient,
    RecipeStep,
    RecipeStepEvidence,
    Recording,
    Speaker,
    TranscriptSegment,
)


def test_all_models_register_with_metadata():
    assert set(Base.metadata.tables) == {
        "speakers",
        "recordings",
        "transcript_segments",
        "ambiguity_cues",
        "calibration_profiles",
        "calibration_rules",
        "calibration_versions",
        "recipes",
        "recipe_ingredients",
        "recipe_steps",
        "recipe_step_evidence",
    }


def test_nullability_and_defaults():
    assert Recording.duration_ms.nullable
    assert TranscriptSegment.normalized_text.nullable
    assert CalibrationRule.context_key.nullable
    assert CalibrationVersion.quantity.nullable and CalibrationVersion.unit.nullable
    assert RecipeIngredient.quantity.nullable and RecipeIngredient.unit.nullable
    assert AmbiguityCue.calibration_version_id.nullable
    assert RecipeIngredient.calibration_version_id.nullable
    assert RecipeStep.visual_checkpoint.nullable
    assert not Recipe.title.nullable
    assert Speaker.__table__.c.created_at.server_default is not None
    assert CalibrationVersion.__table__.c.is_current.server_default is not None


def test_foreign_keys_are_restrictive():
    for table in Base.metadata.tables.values():
        for column in table.columns:
            for fk in column.foreign_keys:
                assert fk.ondelete == "RESTRICT"


def test_documented_unique_constraints_and_partial_index():
    assert any(
        {"speaker_id"} == {c.name for c in cst.columns}
        for cst in CalibrationProfile.__table__.constraints
        if hasattr(cst, "columns") and cst.__class__.__name__ == "UniqueConstraint"
    )
    assert any(
        {"recording_id"} == {c.name for c in cst.columns}
        for cst in Recipe.__table__.constraints
        if cst.__class__.__name__ == "UniqueConstraint"
    )
    indexes = list(CalibrationVersion.__table__.indexes)
    current = next(index for index in indexes if index.name == "uq_calibration_versions_current")
    assert current.unique
    assert "is_current = TRUE" in str(current.dialect_options["postgresql"]["where"])
    assert any(
        c.name == "uq_calibration_versions_rule_version"
        for c in CalibrationVersion.__table__.constraints
    )
    assert any(
        c.name == "uq_recipe_steps_recipe_step_number" for c in RecipeStep.__table__.constraints
    )


def test_numeric_quantities_and_text_statuses():
    assert isinstance(CalibrationVersion.__table__.c.quantity.type, Numeric)
    assert isinstance(RecipeIngredient.__table__.c.quantity.type, Numeric)
    for model, fields in (
        (Recording, ("status",)),
        (AmbiguityCue, ("category", "status")),
        (Recipe, ("status",)),
        (RecipeIngredient, ("calibration_status",)),
    ):
        for field in fields:
            assert isinstance(model.__table__.c[field].type, Text)


def test_timestamp_checks_exist():
    assert any(
        c.name == "ck_transcript_segment_times" for c in TranscriptSegment.__table__.constraints
    )
    assert any(
        c.name == "ck_recipe_evidence_clip_times" for c in RecipeStepEvidence.__table__.constraints
    )
