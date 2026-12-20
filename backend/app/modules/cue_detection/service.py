"""Persist ambiguity cues for a recording's transcript segments."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AmbiguityCue, Recording, TranscriptSegment
from app.modules import statuses
from app.modules.cue_detection.detector import (
    DetectedCue,
    detect_cues,
    extract_context,
    find_ingredients,
    normalize_phrase,
)


@dataclass(frozen=True)
class CueContext:
    """Ingredient and context derived from the cue's transcript line (deterministic)."""

    ingredient: str | None
    context_key: str | None


@dataclass(frozen=True)
class LocatedCue:
    """A match in the joined transcript, mapped back to its word-level segments."""

    cue: DetectedCue
    start_segment: TranscriptSegment
    end_segment: TranscriptSegment


def detect_recording_cues(db: Session, recording_id: uuid.UUID) -> list[LocatedCue]:
    """Scan all segment text as one transcript and retain the match's source span.

    AWS commonly stores one word per segment. Joining with spaces allows phrases to cross
    those boundaries while the offsets still map back to the original audio segments.
    """
    return _locate_cues(ordered_segments(db, recording_id))


def _locate_cues(segments: list[TranscriptSegment]) -> list[LocatedCue]:
    if not segments:
        return []
    text_parts: list[str] = []
    ranges: list[tuple[int, int, TranscriptSegment]] = []
    cursor = 0
    for segment in segments:
        if text_parts:
            cursor += 1
        start = cursor
        text_parts.append(segment.original_text)
        cursor += len(segment.original_text)
        ranges.append((start, cursor, segment))
    full_text = " ".join(text_parts)
    located: list[LocatedCue] = []
    for cue in detect_cues(full_text):
        first = next((s for start, end, s in ranges if start <= cue.start < end), None)
        last = next((s for start, end, s in ranges if start < cue.end <= end), None)
        if first is None or last is None:
            continue
        located.append(LocatedCue(cue, first, last))
    return located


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
        (c.transcript_segment_id, normalize_phrase(c.phrase))
        for c in db.scalars(select(AmbiguityCue).where(AmbiguityCue.recording_id == recording_id))
    }
    for located in detect_recording_cues(db, recording_id):
        cue = located.cue
        cue_key = (located.start_segment.id, cue.phrase_key)
        if cue_key in existing:
            continue
        existing.add(cue_key)
        db.add(
            AmbiguityCue(
                recording_id=recording_id,
                transcript_segment_id=located.start_segment.id,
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
    segments = sorted(cue.recording.transcript_segments, key=lambda segment: segment.start_ms)
    for located in _locate_cues(segments):
        detected = located.cue
        if located.start_segment.id == cue.transcript_segment_id and normalize_phrase(
            detected.phrase
        ) == normalize_phrase(cue.phrase):
            ingredient, context = detected.ingredient, detected.context_key
            break
    else:
        mentions = find_ingredients(text)
        ingredient = mentions[0].ingredient if mentions else None
        context = extract_context(text)
    return CueContext(ingredient, context or recording_context(cue.recording))


def cue_audio_bounds(cue: AmbiguityCue) -> tuple[int, int]:
    """Return the complete matched phrase's audio interval from its source segments."""
    segments = sorted(cue.recording.transcript_segments, key=lambda segment: segment.start_ms)
    for located in _locate_cues(segments):
        if located.start_segment.id == cue.transcript_segment_id and normalize_phrase(
            located.cue.phrase
        ) == normalize_phrase(cue.phrase):
            return located.start_segment.start_ms, located.end_segment.end_ms
    return cue.transcript_segment.start_ms, cue.transcript_segment.end_ms
