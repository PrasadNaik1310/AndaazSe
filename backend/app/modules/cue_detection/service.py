"""Persist ambiguity cues for a recording's transcript segments."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AmbiguityCue, Recording, TranscriptSegment
from app.modules import statuses
from app.modules.cue_detection.detector import detect_cues, extract_context, find_ingredients


@dataclass(frozen=True)
class CueContext:
    """Ingredient and context derived from the cue's transcript line (deterministic)."""

    ingredient: str | None
    context_key: str | None


def ordered_segments(db: Session, recording_id: uuid.UUID) -> list[TranscriptSegment]:
    return list(
        db.scalars(
            select(TranscriptSegment)
            .where(TranscriptSegment.recording_id == recording_id)
            .order_by(TranscriptSegment.start_ms, TranscriptSegment.id)
        )
    )


def detect_and_store_cues(db: Session, recording_id: uuid.UUID) -> list[AmbiguityCue]:
    """Run cue detection over every segment. Idempotent: existing cues are kept, not duplicated.

    Intended to be called by the processing worker's CUE_DETECTION stage, and exposed as an
    endpoint so the stage can be re-run by hand.
    """
    if db.get(Recording, recording_id) is None:
        raise LookupError("recording not found")
    existing = {
        (c.transcript_segment_id, c.phrase)
        for c in db.scalars(select(AmbiguityCue).where(AmbiguityCue.recording_id == recording_id))
    }
    for segment in ordered_segments(db, recording_id):
        for cue in detect_cues(segment.original_text):
            if (segment.id, cue.phrase) in existing:
                continue
            existing.add((segment.id, cue.phrase))
            db.add(
                AmbiguityCue(
                    recording_id=recording_id,
                    transcript_segment_id=segment.id,
                    phrase=cue.phrase,
                    category=cue.category,
                    status=statuses.CUE_UNRESOLVED,
                )
            )
    db.commit()
    return list_cues(db, recording_id)


def list_cues(db: Session, recording_id: uuid.UUID) -> list[AmbiguityCue]:
    return list(
        db.scalars(
            select(AmbiguityCue)
            .join(TranscriptSegment, AmbiguityCue.transcript_segment_id == TranscriptSegment.id)
            .where(AmbiguityCue.recording_id == recording_id)
            .order_by(TranscriptSegment.start_ms, AmbiguityCue.id)
        )
    )


def recording_context(recording: Recording) -> str | None:
    """Dish-level context ("sweet", "tea", ...) from the whole transcript, in spoken order."""
    for segment in sorted(recording.transcript_segments, key=lambda s: s.start_ms):
        context = extract_context(segment.original_text)
        if context is not None:
            return context
    return None


def cue_context(cue: AmbiguityCue) -> CueContext:
    """The cue's own line decides ingredient and context; if the line names no context
    (e.g. "thoda sa cheeni daalo"), the recording's dish context applies."""
    text = cue.transcript_segment.original_text
    ingredient: str | None = None
    context: str | None = None
    for detected in detect_cues(text):
        if detected.phrase == cue.phrase:
            ingredient, context = detected.ingredient, detected.context_key
            break
    else:
        mentions = find_ingredients(text)
        ingredient = mentions[0].ingredient if mentions else None
        context = extract_context(text)
    return CueContext(ingredient, context or recording_context(cue.recording))
