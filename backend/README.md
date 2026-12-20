# Andaaz Se Backend

Python 3.11+ and PostgreSQL are required.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
cp .env.example .env
```

Start PostgreSQL using your OS or package manager's service manager. Create the database using the role configured for your local PostgreSQL authentication:

```bash
createdb andaaz_se
# Or, on systems using the postgres administrative role and peer authentication:
sudo -u postgres createdb andaaz_se
```

`DATABASE_URL` must match your local PostgreSQL authentication configuration: its username, password (if required), host, and port must let the application connect. For example, a password-authenticated local role might use `postgresql+psycopg://USER:PASSWORD@localhost:5432/andaaz_se`. With peer authentication, use a matching local database role or configure password authentication and set the corresponding URL. URL-encode reserved characters in passwords.

Available settings in `.env` include `APP_NAME`, `APP_ENV`, `DEBUG`, `API_V1_PREFIX`, `DATABASE_URL`, `LOG_LEVEL`, `AWS_REGION`, `S3_BUCKET_NAME`, `TRANSCRIBE_LANGUAGE_CODE`, `MAX_AUDIO_FILE_SIZE_BYTES`, `S3_PRESIGNED_URL_EXPIRY_SECONDS`, and `CORS_ORIGINS`. Use the same AWS region for S3 and Transcribe. The default transcription language is `hi-IN`; set it to the language spoken in the recording. Local CORS origins default to `http://localhost:3000` and `http://localhost:5173`.

## Audio upload and transcription API

1. Request an upload URL:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/recordings \
  -H 'Content-Type: application/json' \
  -d '{"speaker_id":"SPEAKER_UUID","filename":"cooking.wav","content_type":"audio/wav","file_size_bytes":123456}'
```

The response contains `recording_id`, `upload_url`, `s3_key`, `expires_in_seconds`, and `upload_headers`. PUT the file bytes directly to `upload_url` with every returned header. The API does not proxy the audio bytes.

2. Verify the uploaded object:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/recordings/RECORDING_UUID/complete
```

Success returns `{"recording_id":"...","status":"UPLOADED"}`.

3. Submit and poll transcription:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/recordings/RECORDING_UUID/transcribe
curl http://127.0.0.1:8000/api/v1/recordings/RECORDING_UUID/transcription
```

The first response reports a deterministic `job_name` and an AWS job state (`QUEUED`, `IN_PROGRESS`, `COMPLETED`, or `FAILED`). Poll the second endpoint until `COMPLETED`; then its `segments` contain `start_ms`, `end_ms`, `original_text`, and nullable `normalized_text`. Original recognized language text is retained; no translation is performed.

## AWS setup for real integration

Set `AWS_REGION`, `S3_BUCKET_NAME`, and `TRANSCRIBE_LANGUAGE_CODE`. Credentials must come from the standard AWS provider chain (environment credentials, shared profile, container/task role, or instance role), never source files. The runtime identity needs `s3:PutObject` for the private recording prefix (presigned upload signing), `s3:HeadObject`/`s3:GetObject` for uploaded media verification and Transcribe access, `transcribe:StartTranscriptionJob`, and `transcribe:GetTranscriptionJob`. Configure the bucket as private with Block Public Access enabled. Ensure the bucket and Transcribe job are in a compatible region and that Transcribe can read the media object. No AWS integration has been run as part of local tests.

Run API: `uvicorn app.main:app --reload` (docs at `/docs`; liveness `/health`; readiness `/api/v1/health/ready`).

Run checks: `pytest`, `ruff check .`, and `ruff format --check .`.

Alembic commands for future schema changes: `alembic revision --autogenerate -m "describe change"` and `alembic upgrade head`. No domain models or automatic table creation are included yet. AWS credentials use the standard provider chain and are not placed in `.env`.
