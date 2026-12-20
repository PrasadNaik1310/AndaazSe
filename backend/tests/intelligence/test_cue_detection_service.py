import json
import uuid
from pathlib import Path

import pytest

from app.api.v1.endpoints.cues import detect_recording_cues as detect_cues_endpoint
from app.models import Recording, Speaker, TranscriptSegment
from app.modules.cue_detection import service
from app.modules.cue_detection.service import cue_audio_bounds, cue_context, detect_and_store_cues
from app.schemas.intelligence import CueDetectionOut


@pytest.fixture
def aws_transcript_recording(db):
    fixture = Path(__file__).parents[1] / "fixtures" / "aws_hinglish_transcript_excerpt.json"
    rows = json.loads(fixture.read_text(encoding="utf-8"))
    speaker = Speaker(display_name="Transcript fixture")
    db.add(speaker)
    db.flush()
    recording = Recording(
        speaker_id=speaker.id,
        s3_key=f"test/{uuid.uuid4()}.mp3",
        status="COMPLETED",
    )
    db.add(recording)
    db.flush()
    for row in rows:
        db.add(
            TranscriptSegment(
                recording_id=recording.id,
                start_ms=row["start_ms"],
                end_ms=row["end_ms"],
                original_text=row["text"],
            )
        )
    db.commit()
    return recording


def test_full_word_level_aws_transcript_is_scanned_and_persisted_idempotently(
    db, aws_transcript_recording
):
    recording = aws_transcript_recording
    first = detect_and_store_cues(db, recording.id)
    second = detect_and_store_cues(db, recording.id)

    phrases = {cue.phrase for cue in first}
    assert "थोड़ा सा ज्यादा" in phrases
    assert "इतना" in phrases
    assert "थोड़ी सी" in phrases
    assert "जितना तुम्हें पसंद हो" in phrases
    assert "हल्का सा गोल्डन" in phrases
    assert len(second) == len(first)
    assert len({(cue.transcript_segment_id, cue.phrase) for cue in second}) == len(second)

    segments = {segment.id: segment for segment in recording.transcript_segments}
    for cue in second:
        assert cue.transcript_segment_id in segments
        start_ms, end_ms = cue_audio_bounds(cue)
        assert start_ms < end_ms
        assert segments[cue.transcript_segment_id].start_ms <= start_ms

    deictic = next(cue for cue in second if cue.phrase == "इतना")
    assert cue_context(deictic).ingredient == "water"


def test_detection_engine_failure_is_not_reported_as_zero_cues(db, monkeypatch):
    speaker = Speaker(display_name="Failure fixture")
    db.add(speaker)
    db.flush()
    recording = Recording(
        speaker_id=speaker.id,
        s3_key=f"test/{uuid.uuid4()}.mp3",
        status="COMPLETED",
    )
    db.add(recording)
    db.commit()

    def fail(*_args, **_kwargs):
        raise RuntimeError("detection provider unavailable")

    monkeypatch.setattr(service, "detect_recording_cues", fail)
    with pytest.raises(RuntimeError, match="detection provider unavailable"):
        detect_and_store_cues(db, recording.id)


def test_endpoint_response_contains_full_cue_contract(db, aws_transcript_recording):
    result = detect_cues_endpoint(aws_transcript_recording.id, db)
    assert isinstance(result, CueDetectionOut)
    assert result.detected is True
    cue = next(item for item in result.cues if item.phrase == "थोड़ा सा ज्यादा")
    assert cue.phrase == "थोड़ा सा ज्यादा"
    assert cue.transcript_segment_id is not None
    assert cue.start_ms == 14609
    assert cue.end_ms == 15569
    assert cue.confidence == 1.0
    assert cue.status == "UNRESOLVED"
    assert cue.calibration_version_id is None
    assert cue.ingredient is None


def test_endpoint_returns_successful_empty_response_for_precise_transcript(db):
    speaker = Speaker(display_name="Precise fixture")
    db.add(speaker)
    db.flush()
    recording = Recording(
        speaker_id=speaker.id,
        s3_key=f"test/{uuid.uuid4()}.mp3",
        status="COMPLETED",
    )
    db.add(recording)
    db.flush()
    db.add(
        TranscriptSegment(
            recording_id=recording.id,
            start_ms=0,
            end_ms=3000,
            original_text="पानी को पांच मिनट उबालो।",
        )
    )
    db.commit()

    result = detect_cues_endpoint(recording.id, db)
    assert result.detected is False
    assert result.message == "No ambiguous instructions detected."
    assert result.cues == []
