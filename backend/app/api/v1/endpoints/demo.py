"""Small routes the mobile client needs that the upload/transcription flow doesn't cover:
create a speaker, read a stored transcript from the database (no AWS call), and seed a
sample recording so the cue -> calibration -> recipe flow can be demoed without S3/Transcribe."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.endpoints.errors import not_found
from app.db.session import get_db
from app.models import Recording, Speaker, TranscriptSegment

router = APIRouter()


class SpeakerIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)


class SpeakerOut(BaseModel):
    speaker_id: uuid.UUID
    display_name: str
    created_at: datetime | None = None


class SegmentOut(BaseModel):
    id: uuid.UUID
    start_ms: int
    end_ms: int
    original_text: str
    normalized_text: str | None


class TranscriptOut(BaseModel):
    recording_id: uuid.UUID
    language: str = "hinglish"
    segments: list[SegmentOut]


class SeedOut(BaseModel):
    speaker_id: uuid.UUID
    recording_id: uuid.UUID
    segments: int


@router.post("/speakers", response_model=SpeakerOut, status_code=201)
def create_speaker(body: SpeakerIn, db: Session = Depends(get_db)):
    speaker = Speaker(display_name=body.display_name.strip())
    db.add(speaker)
    db.commit()
    db.refresh(speaker)
    return SpeakerOut(speaker_id=speaker.id, display_name=speaker.display_name, created_at=speaker.created_at)


@router.get("/speakers/{speaker_id}", response_model=SpeakerOut)
def get_speaker(speaker_id: uuid.UUID, db: Session = Depends(get_db)):
    speaker = db.get(Speaker, speaker_id)
    if speaker is None:
        return not_found("Speaker")
    return SpeakerOut(speaker_id=speaker.id, display_name=speaker.display_name, created_at=speaker.created_at)


@router.get("/recordings/{recording_id}/transcript", response_model=TranscriptOut)
def get_transcript(recording_id: uuid.UUID, db: Session = Depends(get_db)):
    if db.get(Recording, recording_id) is None:
        return not_found("Recording")
    segments = db.scalars(
        select(TranscriptSegment)
        .where(TranscriptSegment.recording_id == recording_id)
        .order_by(TranscriptSegment.start_ms, TranscriptSegment.id)
    ).all()
    return TranscriptOut(
        recording_id=recording_id,
        segments=[
            SegmentOut(id=s.id, start_ms=s.start_ms, end_ms=s.end_ms,
                       original_text=s.original_text, normalized_text=s.normalized_text)
            for s in segments
        ],
    )


SAMPLE = [
    (0, 6500, "Dekho beta, aaj hum sardiyon wala gajar ka halwa banayenge.",
     "Look child, today we will make winter-style carrot halwa."),
    (6500, 13000, "Ek kilo gajar ko achhe se dho ke kaddukas kar lo.",
     "Wash 1 kg of carrots well and grate them."),
    (13000, 21000, "Kadhai mein thoda sa ghee garam karo, gajar daal ke dus minute bhuno.",
     "Heat a little ghee in a kadhai, add the carrots and roast for ten minutes."),
    (21000, 29000, "Phir aadha litre doodh daalo aur dheemi aanch pe pakao jab tak doodh sukh na jaye.",
     "Then add half a litre of milk and cook on low heat until the milk dries up."),
    (29000, 35000, "Kesar itna sa, thode doodh mein bhigo ke daal do.",
     "Soak this much saffron in a little milk and add it."),
    (35000, 41000, "Ab cheeni andaaz se daal do, jitna meetha pasand ho.",
     "Now add sugar by feel, as sweet as you like."),
    (41000, 48000, "Elaichi chutki bhar, aur ek mutthi kaju badaam daal ke mila do.",
     "A pinch of cardamom, and a handful of cashews and almonds, then mix."),
    (48000, 55000, "Jab ghee kinaare chhodne lage, samajh lo halwa tayyar hai.",
     "When the ghee starts leaving the edges, the halwa is ready."),
]


@router.post("/demo/seed", response_model=SeedOut, status_code=201)
def seed_sample(speaker_id: uuid.UUID | None = None, db: Session = Depends(get_db)):
    """Create a transcribed sample recording (Dadi's gajar ka halwa) without S3 or Transcribe."""
    speaker = db.get(Speaker, speaker_id) if speaker_id else None
    if speaker is None:
        speaker = Speaker(display_name="Dadi")
        db.add(speaker)
        db.flush()
    recording = Recording(speaker_id=speaker.id, s3_key="demo/gajar-ka-halwa", status="UPLOADED",
                          duration_ms=SAMPLE[-1][1])
    db.add(recording)
    db.flush()
    for start, end, text, english in SAMPLE:
        db.add(TranscriptSegment(recording_id=recording.id, start_ms=start, end_ms=end,
                                 original_text=text, normalized_text=english))
    db.commit()
    return SeedOut(speaker_id=speaker.id, recording_id=recording.id, segments=len(SAMPLE))
