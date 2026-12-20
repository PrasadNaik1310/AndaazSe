import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.v1.endpoints.errors import error_response, not_found
from app.db.session import get_db
from app.models import AmbiguityCue, Recording
from app.modules.calibration.service import CalibrationConflict, submit_cue_calibration
from app.modules.cue_detection.detector import normalize_phrase
from app.modules.cue_detection.service import (
    cue_audio_bounds,
    cue_context,
    detect_and_store_cues,
    list_cues,
)
from app.schemas.intelligence import (
    CalibrationIn,
    CalibrationOut,
    CueDetailOut,
    CueDetectionOut,
    CueOut,
)

router = APIRouter()


def cue_out(cue: AmbiguityCue) -> CueOut:
    ctx = cue_context(cue)
    ingredient = ctx.ingredient
    start_ms, end_ms = cue_audio_bounds(cue)
    if cue.calibration_version is not None:
        ingredient = cue.calibration_version.rule.ingredient_key
    return CueOut(
        cue_id=cue.id,
        phrase=cue.phrase,
        phrase_key=normalize_phrase(cue.phrase),
        category=cue.category,
        ingredient=ingredient,
        context=ctx.context_key,
        status=cue.status,
        transcript_segment_id=cue.transcript_segment_id,
        calibration_version_id=cue.calibration_version_id,
        start_ms=start_ms,
        end_ms=end_ms,
        confidence=1.0,
    )


@router.post("/recordings/{recording_id}/cues/detect", response_model=CueDetectionOut)
def detect_recording_cues(recording_id: uuid.UUID, db: Session = Depends(get_db)):
    """Detect and persist all cues, explicitly reporting a successful empty result."""
    if db.get(Recording, recording_id) is None:
        return not_found("Recording")
    cues = [cue_out(c) for c in detect_and_store_cues(db, recording_id)]
    return CueDetectionOut(
        recording_id=recording_id,
        detected=bool(cues),
        message=(
            f"Detected {len(cues)} ambiguous instruction(s)."
            if cues
            else "No ambiguous instructions detected."
        ),
        cues=cues,
    )


@router.get("/recordings/{recording_id}/cues", response_model=list[CueOut])
def get_recording_cues(recording_id: uuid.UUID, db: Session = Depends(get_db)):
    if db.get(Recording, recording_id) is None:
        return not_found("Recording")
    return [cue_out(c) for c in list_cues(db, recording_id)]


@router.get("/cues/{cue_id}", response_model=CueDetailOut)
def get_cue(cue_id: uuid.UUID, db: Session = Depends(get_db)):
    cue = db.get(AmbiguityCue, cue_id)
    if cue is None:
        return not_found("Cue")
    segment = cue.transcript_segment
    return CueDetailOut(
        **cue_out(cue).model_dump(),
        original_text=segment.original_text,
        start_ms=segment.start_ms,
        end_ms=segment.end_ms,
    )


@router.post("/cues/{cue_id}/calibration", response_model=CalibrationOut, status_code=201)
def calibrate_cue(cue_id: uuid.UUID, body: CalibrationIn, db: Session = Depends(get_db)):
    cue = db.get(AmbiguityCue, cue_id)
    if cue is None:
        return not_found("Cue")
    try:
        result = submit_cue_calibration(
            db, cue, body.ingredient, body.quantity, body.unit, body.context_key
        )
    except CalibrationConflict as conflict:
        current = conflict.current
        return error_response(
            409,
            "CALIBRATION_CONFLICT",
            "A different calibration already exists for this phrase, ingredient, and context.",
            {
                "calibration_rule_id": str(conflict.rule.id),
                "current_version": current.version,
                "existing": {
                    "quantity": _num(current.quantity),
                    "unit": current.unit,
                },
                "proposed": {
                    "quantity": _num(conflict.proposed_quantity),
                    "unit": conflict.proposed_unit,
                },
            },
        )
    out = CalibrationOut(
        calibration_rule_id=result.rule.id,
        calibration_version_id=result.version.id,
        version=result.version.version,
        quantity=result.version.quantity,
        unit=result.version.unit,
        status="CALIBRATED",
    )
    if not result.created:
        return JSONResponse(status_code=200, content=out.model_dump(mode="json"))
    return out


def _num(value):
    return None if value is None else float(value)
