import logging
import uuid
from pathlib import PurePath

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models import Recording, Speaker
from app.modules.audio.s3 import S3AudioService
from app.schemas.recording import (
    RecordingCompletionResponse,
    RecordingResponse,
    RecordingUploadRequest,
    RecordingUploadResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()
SUPPORTED_AUDIO = {
    ".aac": {"audio/aac"},
    ".m4a": {"audio/mp4", "audio/x-m4a"},
    ".mp3": {"audio/mpeg", "audio/mp3"},
    ".ogg": {"audio/ogg", "application/ogg"},
    ".wav": {"audio/wav", "audio/x-wav", "audio/wave"},
    ".webm": {"audio/webm"},
}


def get_s3_service() -> S3AudioService:
    return S3AudioService()


def recording_response(recording: Recording) -> RecordingResponse:
    return RecordingResponse(
        recording_id=recording.id,
        speaker_id=recording.speaker_id,
        s3_key=recording.s3_key,
        status=recording.status,
        duration_ms=recording.duration_ms,
        created_at=recording.created_at,
    )


@router.post("", response_model=RecordingUploadResponse, status_code=status.HTTP_201_CREATED)
def create_recording_upload(
    payload: RecordingUploadRequest,
    db: Session = Depends(get_db),
    s3: S3AudioService = Depends(get_s3_service),
) -> RecordingUploadResponse:
    settings = get_settings()
    extension = PurePath(payload.filename).suffix.lower()
    allowed_types = SUPPORTED_AUDIO.get(extension)
    if not allowed_types or payload.content_type.lower() not in allowed_types:
        raise HTTPException(422, detail={"code": "UNSUPPORTED_AUDIO_FORMAT"})
    if payload.file_size_bytes > settings.max_audio_file_size_bytes:
        raise HTTPException(413, detail={"code": "FILE_TOO_LARGE"})
    speaker = db.get(Speaker, payload.speaker_id)
    if speaker is None:
        raise HTTPException(404, detail={"code": "SPEAKER_NOT_FOUND"})

    recording_id = uuid.uuid4()
    key = f"recordings/{payload.speaker_id}/{recording_id}{extension}"
    recording = Recording(
        id=recording_id,
        speaker_id=speaker.id,
        s3_key=key,
        status="PENDING_UPLOAD",
    )
    db.add(recording)
    try:
        upload_url = s3.create_upload_url(
            key,
            payload.content_type.lower(),
            payload.file_size_bytes,
            settings.s3_presigned_url_expiry_seconds,
        )
        db.commit()
    except (BotoCoreError, ClientError) as exc:
        db.rollback()
        logger.exception("Could not create audio upload URL")
        raise HTTPException(502, detail={"code": "S3_UPLOAD_URL_ERROR"}) from exc
    except Exception:
        db.rollback()
        raise
    return RecordingUploadResponse(
        recording_id=recording_id,
        upload_url=upload_url,
        s3_key=key,
        expires_in_seconds=settings.s3_presigned_url_expiry_seconds,
        upload_headers={
            "Content-Type": payload.content_type.lower(),
            "Content-Length": str(payload.file_size_bytes),
            "x-amz-meta-file-size-bytes": str(payload.file_size_bytes),
        },
    )


@router.post("/{recording_id}/complete", response_model=RecordingCompletionResponse)
def complete_recording_upload(
    recording_id: uuid.UUID,
    db: Session = Depends(get_db),
    s3: S3AudioService = Depends(get_s3_service),
) -> RecordingCompletionResponse:
    recording = db.get(Recording, recording_id)
    if recording is None:
        raise HTTPException(404, detail={"code": "RECORDING_NOT_FOUND"})
    if recording.status == "UPLOADED":
        return RecordingCompletionResponse(recording_id=recording.id, status=recording.status)
    try:
        head = s3.head_object(recording.s3_key)
    except ClientError as exc:
        if S3AudioService.is_missing_object_error(exc):
            raise HTTPException(409, detail={"code": "S3_OBJECT_NOT_FOUND"}) from exc
        logger.exception("S3 object verification failed")
        raise HTTPException(502, detail={"code": "S3_VERIFICATION_FAILED"}) from exc
    except BotoCoreError as exc:
        logger.exception("S3 object verification failed")
        raise HTTPException(502, detail={"code": "S3_VERIFICATION_FAILED"}) from exc

    expected_size = head.get("Metadata", {}).get("file-size-bytes")
    actual_size = int(head.get("ContentLength", -1))
    if expected_size is None:
        raise HTTPException(422, detail={"code": "S3_SIZE_METADATA_MISSING"})
    if actual_size <= 0:
        raise HTTPException(422, detail={"code": "S3_OBJECT_INVALID"})
    if int(expected_size) != actual_size:
        raise HTTPException(422, detail={"code": "S3_OBJECT_SIZE_MISMATCH"})
    recording.status = "UPLOADED"
    db.commit()
    return RecordingCompletionResponse(recording_id=recording.id, status=recording.status)


@router.get("/{recording_id}", response_model=RecordingResponse)
def get_recording(recording_id: uuid.UUID, db: Session = Depends(get_db)) -> RecordingResponse:
    recording = db.scalar(select(Recording).where(Recording.id == recording_id))
    if recording is None:
        raise HTTPException(404, detail={"code": "RECORDING_NOT_FOUND"})
    return recording_response(recording)
