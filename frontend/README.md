# Andaaz Se — mobile web client

Plain HTML/CSS/JS. No build step, no npm install.

## Run it

```bash
cd frontend
python3 -m http.server 5173        # Windows: python -m http.server 5173
```

Open http://localhost:5173 in Chrome. For a phone-sized view on a laptop the page already
draws a phone frame; for a real phone layout press F12 → device toolbar (Ctrl+Shift+M) → iPhone 12 Pro.

Port 5173 matters: the backend's default `CORS_ORIGINS` allows `http://localhost:5173`.

## Demo mode vs live mode

- **Demo data** (default): works offline. Tap "Try with Dadi's gajar ka halwa". Clip playback reads the
  Hinglish line aloud with the browser's voice, since there is no real audio behind the mock.
- **Live backend**: start FastAPI, then ⚙︎ on the home screen → "Live backend" → API base URL
  (default `http://localhost:8000/api/v1`) → Save. "Test connection" hits `/health`.
  You can leave Speaker ID blank, click Save, and upload a recording. During processing, the app
  creates a speaker from the name on the home screen and stores the returned ID in browser storage.
  The app requests a presigned S3 URL, uploads the file directly to S3, confirms the upload,
  submits AWS Transcribe, and polls for timestamped transcript segments.
  After transcription, it runs cue detection and supports calibration, recipe and cooking screens.
  Playback can seek inside the recording kept in the current browser session.

## Screens → API

| Screen | Calls |
| --- | --- |
| Home | – |
| Record / Upload | MediaRecorder / file picker (local preview) |
| Processing | `POST /speakers`, `POST /recordings` (metadata), direct presigned S3 `PUT`, `POST /recordings/{id}/complete`, `POST /recordings/{id}/transcribe`, poll `GET /recordings/{id}/transcription` |
| Transcript | `GET /recordings/{id}/transcript` |
| Ambiguity | `POST /recordings/{id}/cues/detect` (idempotent), `GET /speakers/{id}/calibrations` |
| Calibration | `POST /cues/{id}/calibration`; on 409 `CALIBRATION_CONFLICT` → keep, or `POST /calibration-rules/{rule}/versions` |
| Recipe | `POST /recordings/{id}/recipe?regenerate=true`, poll `GET /recipes/{id}` |
| Cooking mode | `GET /recipes/{id}/cooking-mode` |
| Audio evidence | `GET /recipes/{id}/steps/{step}/evidence` |

Labels: CALIBRATED (helper confirmed), STATED (cook said the amount), APPROXIMATE (vague, not measured),
UNRESOLVED (shown, not said). The UI never fills in an amount the backend left empty.
