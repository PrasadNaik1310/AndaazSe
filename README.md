# Andaaz Se

Andaaz Se is an audio-first cooking assistant. A cook records or selects an audio file, the
backend stores it in S3, AWS Transcribe creates a timestamped transcript, and the app uses that
transcript for ambiguity review and recipe/cooking screens.

The original product concept was a mobile app. Because of time constraints, this submission uses
a web-based mobile simulator instead of a native mobile application. The repository's Git commit
history shows how the project came together.

## Project layout

- `backend/` — FastAPI API, PostgreSQL persistence, S3 upload flow, transcription, cue detection,
  calibration, and recipe endpoints.
- `frontend/` — plain HTML/CSS/JavaScript client with demo and live backend modes.
- `Andaaz_Se_API_Contract_v1.0.docx` — API contract reference.
- `Andaaz_Se_Database_Design_v1.1.docx` — database design reference.

## Run locally

Prerequisites: Python 3.11+, PostgreSQL, and (for the live audio workflow) an AWS account with
credentials available through the standard AWS credential provider chain.

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
cp .env.example .env
```

Start PostgreSQL with your system's service manager. Create the local database using the role
configured for your PostgreSQL authentication:

```bash
createdb andaaz_se
# Or, where the postgres administrative role is used:
sudo -u postgres createdb andaaz_se
```

Set `DATABASE_URL` in `backend/.env` to match local PostgreSQL authentication. It must use a role,
password (when required), host, and port that can connect to `andaaz_se`. For example:

```dotenv
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/andaaz_se
```

Apply migrations and start FastAPI:

```bash
alembic upgrade head
uvicorn app.main:app --reload
```

Run these in `backend/`. The backend API is at `http://127.0.0.1:8000`, Swagger UI at
`http://127.0.0.1:8000/docs`, liveness at `http://127.0.0.1:8000/health`, and database readiness at
`http://127.0.0.1:8000/api/v1/health/ready`.

### Frontend

In a separate terminal from the repository root:

```bash
cd frontend
python3 -m http.server 5173
```

Open `http://localhost:5173`. Demo mode works offline. For live mode, open Settings, select
**Live backend**, set the API base URL to `http://localhost:8000/api/v1`, and click **Save**.
Backend CORS allows the local frontend origin by default. Direct browser uploads also require an
S3 bucket CORS policy that allows `PUT` from `http://localhost:5173`.

### Live audio workflow

1. Record or choose an audio file in the frontend.
2. The backend creates/fetches the speaker record, issues a presigned S3 upload URL, and verifies
   the uploaded object.
3. The backend submits an AWS Transcribe job. The frontend polls for its status and transcript.
4. The frontend requests ambiguity detection and then opens calibration, recipe, and cooking
   screens.

The API endpoints used by this flow are documented in `backend/README.md`. AWS setup, required
environment variables, and IAM permissions are also listed there. AWS credentials are not stored
in source files or committed `.env` files.

## Known issues

- **Speaker lookup is not automatic.** Settings Save stores the optional speaker ID locally; it
  does not search PostgreSQL by speaker name. You can leave the ID blank, save, and upload: during
  processing, the app creates a speaker from the home-screen name and stores the returned ID in
  browser storage. To reuse an existing speaker, enter its ID manually. If browser storage is
  cleared, uploading with a blank ID can create another speaker with the same display name.
- **Transcript segments are too granular.** AWS Transcribe output is persisted and displayed as
  timestamped word-level segments. Playback follows those segment boundaries. Recipe reconstruction
  also processes stored segments individually, so generated steps can be fragmented instead of
  grouping words into complete cooking instructions. Logical transcript/step grouping is not yet
  implemented.
- **Transcript JSON download has no automatic retry.** After AWS reports a job complete, the
  backend fetches the transcript JSON with a 30-second network timeout. A TLS or network timeout
  surfaces as an API error even though the AWS job completed. A later request to the transcription
  status endpoint retries the fetch, but the frontend does not retry automatically.
- **S3 CORS is separate from FastAPI CORS.** A missing bucket CORS rule blocks the browser's direct
  upload even when the API is reachable. Allow `PUT` from the exact frontend origin, such as
  `http://localhost:5173` for local development.
- **Transcription polling has a fixed window.** The frontend checks every three seconds and stops
  after roughly ten minutes. Longer jobs require another status request; polling does not continue
  in the background.

## Planned capabilities

These are planned product capabilities and are not currently implemented:

- Real-time notifications when human clarification is required.
- Image-based cooking checkpoint verification.
- Calibration learning from repeated cooking sessions.
- Complete audio evidence linking for every recipe step.
- Automatic speaker diarization for recordings with multiple speakers.
- PDF recipe export and recipe sharing.
- Automatic unit normalization.

## Checks

From `backend/` with the virtual environment active:

```bash
pytest
ruff check .
ruff format --check .
```

