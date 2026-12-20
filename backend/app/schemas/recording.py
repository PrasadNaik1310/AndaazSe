from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class RecordingUploadRequest(BaseModel):
    speaker_id: UUID
    filename: str = Field(min_length=1, max_length=255)
    content_type: str
    file_size_bytes: int = Field(gt=0)


class RecordingUploadResponse(BaseModel):
    recording_id: UUID
    upload_url: str
    s3_key: str
    expires_in_seconds: int
    upload_headers: dict[str, str]


class RecordingResponse(BaseModel):
    recording_id: UUID
    speaker_id: UUID
    s3_key: str
    status: str
    duration_ms: int | None
    created_at: datetime


class RecordingCompletionResponse(BaseModel):
    recording_id: UUID
    status: str


class TranscriptionSegmentResponse(BaseModel):
    id: UUID
    start_ms: int
    end_ms: int
    original_text: str
    normalized_text: str | None


class TranscriptionResponse(BaseModel):
    recording_id: UUID
    job_name: str
    status: str
    failure_reason: str | None = None
    segments: list[TranscriptionSegmentResponse] = Field(default_factory=list)
