import uuid
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

from app.api.v1.endpoints.recordings import get_s3_service
from app.core.config import get_settings
from app.db.session import get_db
from app.models import Recording, Speaker


@pytest.fixture
def recording_dependencies(override_db, monkeypatch):
    db = Mock()
    speaker = Speaker(id=uuid.uuid4(), display_name="Dadi")
    db.get.return_value = speaker
    s3 = Mock()
    s3.create_upload_url.return_value = "https://signed.example/put"
    s3.head_object.return_value = {"ContentLength": 1024, "Metadata": {"file-size-bytes": "1024"}}
    override_db[get_db] = lambda: db
    override_db[get_s3_service] = lambda: s3
    monkeypatch.setattr(
        "app.api.v1.endpoints.recordings.get_settings",
        lambda: get_settings().model_copy(
            update={"s3_presigned_url_expiry_seconds": 600, "max_audio_file_size_bytes": 2048}
        ),
    )
    return db, s3, speaker


def request_payload(speaker_id, **updates):
    return {
        "speaker_id": str(speaker_id),
        "filename": "cooking.wav",
        "content_type": "audio/wav",
        "file_size_bytes": 1024,
        **updates,
    }


def test_create_upload_url(client, recording_dependencies):
    db, s3, speaker = recording_dependencies
    response = client.post("/api/v1/recordings", json=request_payload(speaker.id))
    assert response.status_code == 201
    assert response.json()["upload_url"] == "https://signed.example/put"
    assert response.json()["s3_key"].startswith(f"recordings/{speaker.id}/")
    assert response.json()["expires_in_seconds"] == 600
    assert response.json()["upload_headers"] == {
        "Content-Type": "audio/wav",
        "Content-Length": "1024",
        "x-amz-meta-file-size-bytes": "1024",
    }
    assert db.add.call_args.args[0].status == "PENDING_UPLOAD"
    db.commit.assert_called_once()
    s3.create_upload_url.assert_called_once()


def test_invalid_speaker(client, recording_dependencies):
    db, _, _ = recording_dependencies
    db.get.return_value = None
    response = client.post("/api/v1/recordings", json=request_payload(uuid.uuid4()))
    assert response.status_code == 404


def test_unsupported_audio(client, recording_dependencies):
    _, _, speaker = recording_dependencies
    response = client.post(
        "/api/v1/recordings", json=request_payload(speaker.id, content_type="text/plain")
    )
    assert response.status_code == 422


def test_oversized_audio(client, recording_dependencies):
    _, _, speaker = recording_dependencies
    response = client.post(
        "/api/v1/recordings", json=request_payload(speaker.id, file_size_bytes=2049)
    )
    assert response.status_code == 413


def test_complete_upload(client, recording_dependencies):
    db, s3, _ = recording_dependencies
    record = Recording(
        id=uuid.uuid4(), speaker_id=uuid.uuid4(), s3_key="audio/a.wav", status="PENDING_UPLOAD"
    )
    db.get.return_value = record
    response = client.post(f"/api/v1/recordings/{record.id}/complete")
    assert response.status_code == 200
    assert response.json()["status"] == "UPLOADED"
    db.commit.assert_called_once()
    s3.head_object.assert_called_once_with(record.s3_key)


def test_complete_when_object_missing(client, recording_dependencies):
    db, s3, _ = recording_dependencies
    record = Recording(
        id=uuid.uuid4(), speaker_id=uuid.uuid4(), s3_key="missing.wav", status="PENDING_UPLOAD"
    )
    db.get.return_value = record
    error = ClientError({"Error": {"Code": "404"}}, "HeadObject")
    s3.head_object.side_effect = error
    s3.is_missing_object_error.side_effect = lambda exc: exc.response["Error"]["Code"] == "404"
    response = client.post(f"/api/v1/recordings/{record.id}/complete")
    assert response.status_code == 409
    db.commit.assert_not_called()


def test_complete_rejects_size_mismatch(client, recording_dependencies):
    db, s3, _ = recording_dependencies
    record = Recording(
        id=uuid.uuid4(),
        speaker_id=uuid.uuid4(),
        s3_key="different-size.wav",
        status="PENDING_UPLOAD",
    )
    db.get.return_value = record
    s3.head_object.return_value = {
        "ContentLength": 900,
        "Metadata": {"file-size-bytes": "1024"},
    }
    response = client.post(f"/api/v1/recordings/{record.id}/complete")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "S3_OBJECT_SIZE_MISMATCH"
    assert record.status == "PENDING_UPLOAD"
    db.commit.assert_not_called()


def test_recording_not_found(client, recording_dependencies):
    db, _, _ = recording_dependencies
    db.get.return_value = None
    response = client.post(f"/api/v1/recordings/{uuid.uuid4()}/complete")
    assert response.status_code == 404


def test_repeated_completion_is_idempotent(client, recording_dependencies):
    db, s3, _ = recording_dependencies
    record = Recording(
        id=uuid.uuid4(), speaker_id=uuid.uuid4(), s3_key="audio/a.wav", status="UPLOADED"
    )
    db.get.return_value = record
    response = client.post(f"/api/v1/recordings/{record.id}/complete")
    assert response.status_code == 200
    assert response.json()["status"] == "UPLOADED"
    s3.head_object.assert_not_called()
    db.commit.assert_not_called()


def test_get_recording(client, recording_dependencies):
    db, _, _ = recording_dependencies
    record = Recording(
        id=uuid.uuid4(),
        speaker_id=uuid.uuid4(),
        s3_key="audio/a.wav",
        status="UPLOADED",
        created_at=datetime.now(UTC),
    )
    db.scalar.return_value = record
    response = client.get(f"/api/v1/recordings/{record.id}")
    assert response.status_code == 200
    assert response.json()["recording_id"] == str(record.id)
