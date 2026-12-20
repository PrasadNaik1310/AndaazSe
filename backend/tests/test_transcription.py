import uuid
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError
from httpx import ASGITransport, AsyncClient

from app.api.v1.endpoints.transcription import (
    deterministic_job_name,
    get_transcription_provider,
)
from app.db.session import get_db
from app.main import app
from app.models import Recording, TranscriptSegment
from app.modules.transcription.aws_transcribe import parse_transcript_items
from app.modules.transcription.provider import TranscriptionSnapshot, TranscriptItem


@pytest.fixture
def transcription_deps(override_db):
    db = Mock()
    provider = Mock()
    override_db[get_db] = lambda: db
    override_db[get_transcription_provider] = lambda: provider
    return db, provider


@pytest.fixture
async def async_client(override_db):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


def test_parse_timestamps_and_punctuation():
    result = parse_transcript_items(
        [
            {
                "type": "pronunciation",
                "alternatives": [{"content": "नमक"}],
                "start_time": "1.2",
                "end_time": "1.8",
            },
            {"type": "punctuation", "alternatives": [{"content": ","}]},
            {
                "type": "pronunciation",
                "alternatives": [{"content": "डालो"}],
                "start_time": "2",
                "end_time": "2.5",
            },
            {"type": "punctuation", "alternatives": [{"content": "।"}]},
            {"type": "pronunciation", "alternatives": [{"content": "bad"}], "start_time": "bad"},
        ]
    )
    assert result == (TranscriptItem("नमक,", 1200, 1800), TranscriptItem("डालो।", 2000, 2500))


@pytest.mark.anyio
async def test_start_transcription(async_client, transcription_deps):
    db, provider = transcription_deps
    recording = Recording(
        id=uuid.uuid4(), speaker_id=uuid.uuid4(), s3_key="a.wav", status="UPLOADED"
    )
    db.get.return_value = recording
    provider.start.return_value = TranscriptionSnapshot("job", "QUEUED")
    response = await async_client.post(f"/api/v1/recordings/{recording.id}/transcribe")
    assert response.status_code == 202
    assert response.json()["status"] == "QUEUED"
    assert response.json()["job_name"] == deterministic_job_name(recording.id)
    assert provider.start.call_args.args[0] == deterministic_job_name(recording.id)


@pytest.mark.anyio
async def test_missing_recording(async_client, transcription_deps):
    db, _ = transcription_deps
    db.get.return_value = None
    response = await async_client.post(f"/api/v1/recordings/{uuid.uuid4()}/transcribe")
    assert response.status_code == 404


@pytest.mark.anyio
async def test_recording_must_be_uploaded(async_client, transcription_deps):
    db, provider = transcription_deps
    db.get.return_value = Recording(
        id=uuid.uuid4(), speaker_id=uuid.uuid4(), s3_key="a", status="PENDING_UPLOAD"
    )
    response = await async_client.post(f"/api/v1/recordings/{db.get.return_value.id}/transcribe")
    assert response.status_code == 409
    provider.start.assert_not_called()


@pytest.mark.anyio
async def test_poll_processing(async_client, transcription_deps):
    db, provider = transcription_deps
    recording = Recording(id=uuid.uuid4(), speaker_id=uuid.uuid4(), s3_key="a", status="UPLOADED")
    db.get.return_value = recording
    provider.get.return_value = TranscriptionSnapshot("job", "IN_PROGRESS")
    response = await async_client.get(f"/api/v1/recordings/{recording.id}/transcription")
    assert response.status_code == 200
    assert response.json()["status"] == "IN_PROGRESS"
    db.add_all.assert_not_called()


@pytest.mark.anyio
async def test_poll_persists_segments_once(async_client, transcription_deps):
    db, provider = transcription_deps
    recording = Recording(id=uuid.uuid4(), speaker_id=uuid.uuid4(), s3_key="a", status="UPLOADED")
    db.get.return_value = recording
    db.scalars.return_value.all.return_value = []
    provider.get.return_value = TranscriptionSnapshot(
        "job", "COMPLETED", items=(TranscriptItem("नमक", 100, 500),)
    )
    response = await async_client.get(f"/api/v1/recordings/{recording.id}/transcription")
    assert response.status_code == 200
    assert response.json()["segments"][0]["original_text"] == "नमक"
    segment = db.add_all.call_args.args[0][0]
    assert isinstance(segment, TranscriptSegment)
    assert segment.normalized_text is None
    db.commit.assert_called_once()


@pytest.mark.anyio
async def test_poll_does_not_duplicate_existing_segments(async_client, transcription_deps):
    db, provider = transcription_deps
    recording = Recording(id=uuid.uuid4(), speaker_id=uuid.uuid4(), s3_key="a", status="UPLOADED")
    db.get.return_value = recording
    existing = TranscriptSegment(
        id=uuid.uuid4(),
        recording_id=recording.id,
        start_ms=1,
        end_ms=4,
        original_text="h",
        normalized_text=None,
    )
    db.scalars.return_value.all.return_value = [existing]
    provider.get.return_value = TranscriptionSnapshot("job", "COMPLETED", items=())
    response = await async_client.get(f"/api/v1/recordings/{recording.id}/transcription")
    assert response.status_code == 200
    assert len(response.json()["segments"]) == 1
    db.add_all.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.anyio
async def test_poll_failed(async_client, transcription_deps):
    db, provider = transcription_deps
    recording = Recording(id=uuid.uuid4(), speaker_id=uuid.uuid4(), s3_key="a", status="UPLOADED")
    db.get.return_value = recording
    provider.get.return_value = TranscriptionSnapshot("job", "FAILED", failure_reason="bad media")
    response = await async_client.get(f"/api/v1/recordings/{recording.id}/transcription")
    assert response.status_code == 200
    assert response.json()["status"] == "FAILED"
    assert response.json()["failure_reason"] == "bad media"


def test_duplicate_submission_returns_existing_job():
    from app.modules.transcription.aws_transcribe import AwsTranscribeProvider

    client = Mock()
    client.start_transcription_job.side_effect = ClientError(
        {"Error": {"Code": "ConflictException", "Message": "already exists"}},
        "StartTranscriptionJob",
    )
    client.get_transcription_job.return_value = {
        "TranscriptionJob": {
            "TranscriptionJobName": "job",
            "TranscriptionJobStatus": "IN_PROGRESS",
        }
    }
    provider = AwsTranscribeProvider(client=client)
    snapshot = provider.start("job", "s3://bucket/key", "hi-IN")
    assert snapshot.status == "IN_PROGRESS"
    client.start_transcription_job.assert_called_once()
    client.get_transcription_job.assert_called_once_with(TranscriptionJobName="job")
