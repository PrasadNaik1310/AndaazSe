import logging
import uuid

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models import Recording, TranscriptSegment
from app.modules.transcription.aws_transcribe import AwsTranscribeProvider
from app.modules.transcription.provider import TranscriptionProvider
from app.schemas.recording import TranscriptionResponse, TranscriptionSegmentResponse

logger = logging.getLogger(__name__)
router = APIRouter()


def get_transcription_provider() -> TranscriptionProvider:
    return AwsTranscribeProvider()


def deterministic_job_name(recording_id: uuid.UUID) -> str:
    return f"andaaz-{recording_id.hex}"


def _map_status(status: str) -> str:
    return {"IN_PROGRESS": "IN_PROGRESS", "QUEUED": "QUEUED"}.get(status, status)


@router.post("/{recording_id}/transcribe", response_model=TranscriptionResponse, status_code=202)
def start_transcription(
    recording_id: uuid.UUID,
    db: Session = Depends(get_db),
    provider: TranscriptionProvider = Depends(get_transcription_provider),
) -> TranscriptionResponse:
    recording = db.get(Recording, recording_id)
    if recording is None:
        raise HTTPException(404, detail={"code": "RECORDING_NOT_FOUND"})
    if recording.status != "UPLOADED":
        raise HTTPException(409, detail={"code": "RECORDING_NOT_UPLOADED"})
    settings = get_settings()
    job_name = deterministic_job_name(recording.id)
    try:
        snapshot = provider.start(
            job_name,
            f"s3://{settings.s3_bucket_name}/{recording.s3_key}",
            settings.transcribe_language_code,
        )
    except (BotoCoreError, ClientError, ValueError) as exc:
        logger.exception("Transcription job submission failed")
        raise HTTPException(502, detail={"code": "TRANSCRIPTION_SUBMISSION_FAILED"}) from exc
    return TranscriptionResponse(
        recording_id=recording.id,
        job_name=job_name,
        status=_map_status(snapshot.status),
        failure_reason=snapshot.failure_reason if snapshot.status == "FAILED" else None,
    )


@router.get("/{recording_id}/transcription", response_model=TranscriptionResponse)
def get_transcription(
    recording_id: uuid.UUID,
    db: Session = Depends(get_db),
    provider: TranscriptionProvider = Depends(get_transcription_provider),
) -> TranscriptionResponse:
    recording = db.get(Recording, recording_id)
    if recording is None:
        raise HTTPException(404, detail={"code": "RECORDING_NOT_FOUND"})
    job_name = deterministic_job_name(recording.id)
    try:
        snapshot = provider.get(job_name)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in {
            "NotFoundException",
            "BadRequestException",
        }:
            raise HTTPException(404, detail={"code": "TRANSCRIPTION_JOB_NOT_FOUND"}) from exc
        logger.exception("Transcription status lookup failed")
        raise HTTPException(502, detail={"code": "TRANSCRIPTION_STATUS_FAILED"}) from exc
    except BotoCoreError as exc:
        logger.exception("Transcription status lookup failed")
        raise HTTPException(502, detail={"code": "TRANSCRIPTION_STATUS_FAILED"}) from exc

    if snapshot.status == "FAILED":
        return TranscriptionResponse(
            recording_id=recording.id,
            job_name=job_name,
            status="FAILED",
            failure_reason=snapshot.failure_reason or "Transcription failed.",
        )
    if snapshot.status != "COMPLETED":
        return TranscriptionResponse(
            recording_id=recording.id, job_name=job_name, status=_map_status(snapshot.status)
        )

    existing = db.scalars(
        select(TranscriptSegment)
        .where(TranscriptSegment.recording_id == recording.id)
        .order_by(TranscriptSegment.start_ms, TranscriptSegment.id)
    ).all()
    if not existing:
        segments = [
            TranscriptSegment(
                recording_id=recording.id,
                start_ms=item.start_ms,
                end_ms=item.end_ms,
                original_text=item.text,
                normalized_text=None,
            )
            for item in snapshot.items
        ]
        try:
            db.add_all(segments)
            db.commit()
        except Exception:
            db.rollback()
            raise
        existing = segments
    return TranscriptionResponse(
        recording_id=recording.id,
        job_name=job_name,
        status="COMPLETED",
        segments=[
            TranscriptionSegmentResponse(
                id=segment.id,
                start_ms=segment.start_ms,
                end_ms=segment.end_ms,
                original_text=segment.original_text,
                normalized_text=segment.normalized_text,
            )
            for segment in existing
        ],
    )
