"""Recipe reconstruction: transcript + cues + speaker calibration -> structured recipe.

Hard rules (from the frozen design):
- Never invent a quantity. Unknown amounts stay NULL and are labelled APPROXIMATE/UNRESOLVED.
- Only helper-confirmed calibration versions produce CALIBRATED amounts, and each ingredient
  row pins the exact version used so later calibration updates never rewrite this recipe.
- The original Hinglish line stays on the transcript; every step links back to its audio.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    AmbiguityCue,
    CalibrationVersion,
    Recipe,
    RecipeIngredient,
    RecipeStep,
    RecipeStepEvidence,
    TranscriptSegment,
)
from app.modules import statuses
from app.modules.calibration.service import current_version, match_calibration
from app.modules.cue_detection import lexicon
from app.modules.cue_detection.detector import (
    detect_cues,
    detect_dish,
    extract_checkpoint,
    find_ingredients,
    find_stated_quantities,
    is_actionable,
    normalize_phrase,
)
from app.modules.cue_detection.service import cue_context, list_cues, ordered_segments
from app.modules.recipe.language_model import RecipeLanguageModel, StepDraft

logger = logging.getLogger(__name__)


@dataclass
class CueResolution:
    cue: AmbiguityCue
    ingredient: str | None
    version: CalibrationVersion | None
    status: str

    def render(self) -> str:
        if self.status == statuses.CALIBRATED and self.version is not None:
            amount = format_quantity(self.version.quantity)
            return f"{amount} {self.version.unit}".strip() if self.version.unit else amount
        if self.status == statuses.UNRESOLVED:
            return f'"{self.cue.phrase}" (amount not calibrated yet)'
        return f'"{self.cue.phrase}" (approx.)'


@dataclass
class _StepBuild:
    segment: TranscriptSegment
    draft: StepDraft
    resolutions: dict[str, CueResolution]  # placeholder -> resolution
    extra_segments: list[TranscriptSegment]


def format_quantity(value: Decimal | None) -> str:
    if value is None:
        return ""
    text = format(Decimal(value).normalize(), "f")
    return text


def resolve_cue(db: Session, cue: AmbiguityCue, speaker_id: uuid.UUID) -> CueResolution:
    """Find the current helper-confirmed calibration for a cue, if any. Never guesses."""
    version: CalibrationVersion | None = None
    ingredient: str | None
    if cue.calibration_version_id is not None:
        rule = cue.calibration_version.rule
        ingredient = rule.ingredient_key
        version = current_version(db, rule.id) or cue.calibration_version
    else:
        ctx = cue_context(cue)
        ingredient = ctx.ingredient
        version = match_calibration(
            db, speaker_id, normalize_phrase(cue.phrase), ctx.ingredient, ctx.context_key
        )
    if version is not None and version.quantity is not None:
        status = statuses.CALIBRATED
    elif cue.category == lexicon.DEICTIC_QUANTITY:
        status, version = statuses.UNRESOLVED, None
    else:
        status, version = statuses.APPROXIMATE, None
    return CueResolution(cue, ingredient, version, status)


def _draft_for_segment(
    segment: TranscriptSegment, resolutions: list[CueResolution], counter: list[int]
) -> tuple[StepDraft, dict[str, CueResolution]]:
    text = segment.original_text
    by_phrase: dict[str, list[CueResolution]] = {}
    for r in resolutions:
        by_phrase.setdefault(r.cue.phrase, []).append(r)
    placeholders: dict[str, CueResolution] = {}
    pieces: list[str] = []
    cursor = 0
    for detected in detect_cues(text):
        bucket = by_phrase.get(detected.phrase)
        if not bucket:
            continue
        resolution = bucket.pop(0)
        counter[0] += 1
        token = f"{{{{Q{counter[0]}}}}}"
        placeholders[token] = resolution
        pieces.append(text[cursor : detected.start])
        pieces.append(token)
        cursor = detected.end
    pieces.append(text[cursor:])
    return StepDraft("".join(pieces).strip(), extract_checkpoint(text)), placeholders


def _fill(text: str, placeholders: dict[str, CueResolution]) -> str:
    for token, resolution in placeholders.items():
        text = text.replace(token, resolution.render())
    text = text.strip()
    return text[:1].upper() + text[1:] if text else text


def reconstruct_recipe(db: Session, recipe_id: uuid.UUID, model: RecipeLanguageModel) -> Recipe:
    recipe = db.get(Recipe, recipe_id)
    if recipe is None:
        raise LookupError("recipe not found")
    recipe.status = statuses.RECIPE_PROCESSING
    db.commit()
    try:
        _build(db, recipe, model)
        recipe.status = statuses.RECIPE_COMPLETED
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Recipe reconstruction failed for recipe %s", recipe_id)
        recipe = db.get(Recipe, recipe_id)
        recipe.status = statuses.RECIPE_FAILED
        db.commit()
        raise
    db.refresh(recipe)
    return recipe


def _clear_previous_output(db: Session, recipe: Recipe) -> None:
    step_ids = select(RecipeStep.id).where(RecipeStep.recipe_id == recipe.id)
    db.execute(delete(RecipeStepEvidence).where(RecipeStepEvidence.recipe_step_id.in_(step_ids)))
    db.execute(delete(RecipeStep).where(RecipeStep.recipe_id == recipe.id))
    db.execute(delete(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe.id))
    db.flush()


def _build(db: Session, recipe: Recipe, model: RecipeLanguageModel) -> None:
    recording = recipe.recording
    speaker = recording.speaker
    _clear_previous_output(db, recipe)

    segments = ordered_segments(db, recording.id)
    cues_by_segment: dict[uuid.UUID, list[CueResolution]] = {}
    all_resolutions: list[CueResolution] = []
    for cue in list_cues(db, recording.id):
        resolution = resolve_cue(db, cue, speaker.id)
        cues_by_segment.setdefault(cue.transcript_segment_id, []).append(resolution)
        all_resolutions.append(resolution)

    # Steps: every actionable line is a step; chatter is attached as extra evidence.
    # Intro lines before the first step are attached to the first step.
    builds: list[_StepBuild] = []
    leading: list[TranscriptSegment] = []
    counter = [0]
    for segment in segments:
        resolutions = cues_by_segment.get(segment.id, [])
        if not resolutions and not is_actionable(segment.original_text):
            (builds[-1].extra_segments if builds else leading).append(segment)
            continue
        draft, placeholders = _draft_for_segment(segment, list(resolutions), counter)
        builds.append(_StepBuild(segment, draft, placeholders, []))
    if builds and leading:
        builds[0].extra_segments[:0] = leading

    full_text = " ".join(s.original_text for s in segments)
    dish = detect_dish(full_text)
    interpretation = model.interpret([b.draft for b in builds], dish)

    for number, (build, interpreted) in enumerate(
        zip(builds, interpretation.instructions, strict=True), start=1
    ):
        instruction = _fill(interpreted or build.draft.text, build.resolutions)
        if interpreted and build.segment.normalized_text is None:
            build.segment.normalized_text = instruction
        step = RecipeStep(
            recipe_id=recipe.id,
            step_number=number,
            instruction=instruction,
            visual_checkpoint=build.draft.checkpoint,
        )
        db.add(step)
        db.flush()
        for seg in [build.segment, *build.extra_segments]:
            db.add(
                RecipeStepEvidence(
                    recipe_step_id=step.id,
                    transcript_segment_id=seg.id,
                    clip_start_ms=seg.start_ms,
                    clip_end_ms=seg.end_ms,
                )
            )

    _add_ingredients(db, recipe, segments, all_resolutions)
    recipe.title = interpretation.title or dish or f"{speaker.display_name}'s recipe"


_PRIORITY = {
    statuses.CALIBRATED: 0,
    statuses.STATED: 1,
    statuses.UNRESOLVED: 2,  # a cue we know is unmeasured beats a bare mention
    statuses.APPROXIMATE: 3,
}


def _add_ingredients(
    db: Session,
    recipe: Recipe,
    segments: list[TranscriptSegment],
    resolutions: list[CueResolution],
) -> None:
    # (status, quantity, unit, version) per ingredient, in order of first mention.
    best: dict[str, tuple[str, Decimal | None, str | None, CalibrationVersion | None]] = {}

    def offer(ingredient, status, quantity=None, unit=None, version=None):
        current = best.get(ingredient)
        if current is None or _PRIORITY[status] < _PRIORITY[current[0]]:
            best[ingredient] = (status, quantity, unit, version)

    for segment in segments:
        for mention in find_ingredients(segment.original_text):
            best.setdefault(mention.ingredient, (statuses.APPROXIMATE, None, None, None))
        for stated in find_stated_quantities(segment.original_text):
            offer(stated.ingredient, statuses.STATED, stated.quantity, stated.unit)
    for r in resolutions:
        if not r.ingredient:
            continue
        if r.status == statuses.CALIBRATED and r.version is not None:
            offer(r.ingredient, r.status, r.version.quantity, r.version.unit, r.version)
        else:
            offer(r.ingredient, r.status)

    for ingredient, (status, quantity, unit, version) in best.items():
        db.add(
            RecipeIngredient(
                recipe_id=recipe.id,
                ingredient=ingredient,
                quantity=quantity,
                unit=unit,
                calibration_status=status,
                calibration_version_id=version.id if version is not None else None,
            )
        )
