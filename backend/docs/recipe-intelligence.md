# Recipe intelligence (Owner B)

Turns a stored transcript into ambiguity cues, speaker calibrations and a structured recipe.

## Pipeline

1. **Cue detection** (`app/modules/cue_detection`). A Hinglish lexicon finds phrases such as
   "thoda sa", "mutthi bhar", "chutki bhar", "itna", "swaad anusaar", and links each to the
   nearest ingredient (namak -> salt, cheeni -> sugar, ...) and a cooking context (tempering,
   sweet, tea, curry...). If the cue's own line names no context, the recording's dish
   context applies. Bare "thoda"/"itna"/"aise" only count when an ingredient follows, so
   "thoda pakne do" is not a quantity cue. Detection is deterministic and idempotent.
   The worker's `CUE_DETECTION` stage should call `detect_and_store_cues(db, recording_id)`.
2. **Calibration** (`app/modules/calibration`). Key = speaker + phrase_key + ingredient +
   context. A helper-confirmed value creates rule v1; the same value again reuses it (200); a
   different value returns `409 CALIBRATION_CONFLICT`. Updates go through
   `POST /calibration-rules/{id}/versions` with `expected_current_version` (409
   `VERSION_MISMATCH` if stale). Versions are append-only; exactly one is current. Matching
   prefers the exact context, then the context-free rule.
3. **Recipe reconstruction** (`app/modules/recipe`). Ingredients are labelled:
   - `CALIBRATED`: a helper-confirmed version applied; the row pins `calibration_version_id`.
   - `STATED`: the cook said an explicit amount ("1 litre doodh").
   - `APPROXIMATE`: vague amount or just mentioned; quantity is NULL.
   - `UNRESOLVED`: shown not said ("itna"); quantity is NULL.
   Every actionable line becomes a step with its spoken visual checkpoint ("jab tak gajar
   naram na ho jaye") and audio evidence; chatter is attached as extra evidence.
4. **Claude on Amazon Bedrock** (optional, `RECIPE_LLM_PROVIDER=bedrock`). Rephrases each
   Hinglish line into an English instruction and suggests a title. Ambiguous phrases are
   replaced by `{{Qn}}` placeholders before the call and filled in afterwards, and any line
   that drops a placeholder or contains a number not in the source is rejected and falls
   back to the original line. Provider errors fall back to rules, so generation never fails
   because of the model.

## Endpoints (under `/api/v1`)

| Method | Path | Notes |
|---|---|---|
| POST | `/recordings/{id}/cues/detect` | Re-run detection by hand (idempotent) |
| GET | `/recordings/{id}/cues` | Cues with ingredient, context, status |
| GET | `/cues/{id}` | Cue plus its transcript line and offsets |
| POST | `/cues/{id}/calibration` | 201 new, 200 same value, 409 conflict |
| GET | `/speakers/{id}/calibrations` | Current rules for the speaker |
| GET/POST | `/calibration-rules/{id}/versions` | History / explicit new version |
| POST | `/recordings/{id}/recipe` | 202; `?regenerate=true` rebuilds after new calibrations |
| GET | `/recipes/{id}` (+ `/ingredients`, `/steps`, `/cooking-mode`, `/steps/{sid}/evidence`) | |

`job_id` is `null` until the shared jobs table lands; poll `GET /recipes/{id}` for `status`.
Evidence returns segment offsets; the presigned playback URL belongs to the audio module.

## Tests

`pytest tests/intelligence` runs on SQLite, no PostgreSQL needed. The flow was also checked
against PostgreSQL 16 after `alembic upgrade head`.
