from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)


def created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Speaker(Base):
    __tablename__ = "speakers"
    id: Mapped[uuid.UUID] = uuid_pk()
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = created_at()
    recordings: Mapped[list[Recording]] = relationship(back_populates="speaker")
    calibration_profile: Mapped[CalibrationProfile | None] = relationship(
        back_populates="speaker", uselist=False
    )


class Recording(Base):
    __tablename__ = "recordings"
    id: Mapped[uuid.UUID] = uuid_pk()
    speaker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("speakers.id", ondelete="RESTRICT"), nullable=False
    )
    s3_key: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at()
    speaker: Mapped[Speaker] = relationship(back_populates="recordings")
    transcript_segments: Mapped[list[TranscriptSegment]] = relationship(back_populates="recording")
    ambiguity_cues: Mapped[list[AmbiguityCue]] = relationship(back_populates="recording")
    recipe: Mapped[Recipe | None] = relationship(back_populates="recording", uselist=False)


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"
    __table_args__ = (
        CheckConstraint("start_ms >= 0 AND end_ms > start_ms", name="ck_transcript_segment_times"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    recording_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("recordings.id", ondelete="RESTRICT"), nullable=False
    )
    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str | None] = mapped_column(Text)
    recording: Mapped[Recording] = relationship(back_populates="transcript_segments")
    ambiguity_cues: Mapped[list[AmbiguityCue]] = relationship(back_populates="transcript_segment")
    evidence: Mapped[list[RecipeStepEvidence]] = relationship(back_populates="transcript_segment")


class CalibrationProfile(Base):
    __tablename__ = "calibration_profiles"
    __table_args__ = (UniqueConstraint("speaker_id", name="uq_calibration_profiles_speaker_id"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    speaker_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("speakers.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = created_at()
    speaker: Mapped[Speaker] = relationship(back_populates="calibration_profile")
    rules: Mapped[list[CalibrationRule]] = relationship(back_populates="profile")


class CalibrationRule(Base):
    __tablename__ = "calibration_rules"
    id: Mapped[uuid.UUID] = uuid_pk()
    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("calibration_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    phrase_key: Mapped[str] = mapped_column(Text, nullable=False)
    ingredient_key: Mapped[str] = mapped_column(Text, nullable=False)
    context_key: Mapped[str | None] = mapped_column(Text)
    profile: Mapped[CalibrationProfile] = relationship(back_populates="rules")
    versions: Mapped[list[CalibrationVersion]] = relationship(back_populates="rule")


class CalibrationVersion(Base):
    __tablename__ = "calibration_versions"
    __table_args__ = (
        UniqueConstraint("rule_id", "version", name="uq_calibration_versions_rule_version"),
        Index(
            "uq_calibration_versions_current",
            "rule_id",
            unique=True,
            postgresql_where=text("is_current = TRUE"),
        ),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("calibration_rules.id", ondelete="RESTRICT"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric)
    unit: Mapped[str | None] = mapped_column(Text)
    is_current: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = created_at()
    rule: Mapped[CalibrationRule] = relationship(back_populates="versions")
    ambiguity_cues: Mapped[list[AmbiguityCue]] = relationship(back_populates="calibration_version")
    recipe_ingredients: Mapped[list[RecipeIngredient]] = relationship(
        back_populates="calibration_version"
    )


class AmbiguityCue(Base):
    __tablename__ = "ambiguity_cues"
    id: Mapped[uuid.UUID] = uuid_pk()
    recording_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("recordings.id", ondelete="RESTRICT"), nullable=False
    )
    transcript_segment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transcript_segments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    calibration_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("calibration_versions.id", ondelete="RESTRICT")
    )
    phrase: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    recording: Mapped[Recording] = relationship(back_populates="ambiguity_cues")
    transcript_segment: Mapped[TranscriptSegment] = relationship(back_populates="ambiguity_cues")
    calibration_version: Mapped[CalibrationVersion | None] = relationship(
        back_populates="ambiguity_cues"
    )


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (UniqueConstraint("recording_id", name="uq_recipes_recording_id"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    recording_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("recordings.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = created_at()
    recording: Mapped[Recording] = relationship(back_populates="recipe")
    ingredients: Mapped[list[RecipeIngredient]] = relationship(back_populates="recipe")
    steps: Mapped[list[RecipeStep]] = relationship(back_populates="recipe")


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    id: Mapped[uuid.UUID] = uuid_pk()
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("recipes.id", ondelete="RESTRICT"), nullable=False
    )
    calibration_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("calibration_versions.id", ondelete="RESTRICT")
    )
    ingredient: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric)
    unit: Mapped[str | None] = mapped_column(Text)
    calibration_status: Mapped[str] = mapped_column(Text, nullable=False)
    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")
    calibration_version: Mapped[CalibrationVersion | None] = relationship(
        back_populates="recipe_ingredients"
    )


class RecipeStep(Base):
    __tablename__ = "recipe_steps"
    __table_args__ = (
        UniqueConstraint("recipe_id", "step_number", name="uq_recipe_steps_recipe_step_number"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("recipes.id", ondelete="RESTRICT"), nullable=False
    )
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    visual_checkpoint: Mapped[str | None] = mapped_column(Text)
    recipe: Mapped[Recipe] = relationship(back_populates="steps")
    evidence: Mapped[list[RecipeStepEvidence]] = relationship(back_populates="recipe_step")


class RecipeStepEvidence(Base):
    __tablename__ = "recipe_step_evidence"
    __table_args__ = (
        CheckConstraint(
            "clip_start_ms >= 0 AND clip_end_ms > clip_start_ms",
            name="ck_recipe_evidence_clip_times",
        ),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    recipe_step_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("recipe_steps.id", ondelete="RESTRICT"), nullable=False
    )
    transcript_segment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transcript_segments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    clip_start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    clip_end_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    recipe_step: Mapped[RecipeStep] = relationship(back_populates="evidence")
    transcript_segment: Mapped[TranscriptSegment] = relationship(back_populates="evidence")
