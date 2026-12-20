import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.endpoints.errors import error_response, not_found
from app.db.session import get_db
from app.models import CalibrationRule, Speaker
from app.modules.calibration.service import (
    UpdateNotConfirmed,
    VersionMismatch,
    create_version,
    list_current_rules,
    list_versions,
)
from app.schemas.intelligence import (
    CalibrationRuleOut,
    CalibrationVersionIn,
    CalibrationVersionOut,
    SpeakerCalibrationsOut,
)

router = APIRouter()


def version_out(rule_id, v) -> CalibrationVersionOut:
    return CalibrationVersionOut(
        calibration_rule_id=rule_id,
        calibration_version_id=v.id,
        version=v.version,
        quantity=v.quantity,
        unit=v.unit,
        is_current=v.is_current,
        created_at=v.created_at,
    )


@router.get("/speakers/{speaker_id}/calibrations", response_model=SpeakerCalibrationsOut)
def speaker_calibrations(speaker_id: uuid.UUID, db: Session = Depends(get_db)):
    if db.get(Speaker, speaker_id) is None:
        return not_found("Speaker")
    rules = [
        CalibrationRuleOut(
            calibration_rule_id=rule.id,
            phrase_key=rule.phrase_key,
            ingredient_key=rule.ingredient_key,
            context_key=rule.context_key,
            calibration_version_id=v.id,
            version=v.version,
            quantity=v.quantity,
            unit=v.unit,
        )
        for rule, v in list_current_rules(db, speaker_id)
    ]
    return SpeakerCalibrationsOut(speaker_id=speaker_id, rules=rules)


@router.get("/calibration-rules/{rule_id}/versions", response_model=list[CalibrationVersionOut])
def rule_versions(rule_id: uuid.UUID, db: Session = Depends(get_db)):
    if db.get(CalibrationRule, rule_id) is None:
        return not_found("Calibration rule")
    return [version_out(rule_id, v) for v in list_versions(db, rule_id)]


@router.post(
    "/calibration-rules/{rule_id}/versions",
    response_model=CalibrationVersionOut,
    status_code=201,
)
def new_rule_version(rule_id: uuid.UUID, body: CalibrationVersionIn, db: Session = Depends(get_db)):
    rule = db.get(CalibrationRule, rule_id)
    if rule is None:
        return not_found("Calibration rule")
    try:
        version = create_version(
            db, rule, body.quantity, body.unit, body.expected_current_version, body.confirm_update
        )
    except UpdateNotConfirmed:
        return error_response(
            422, "UPDATE_NOT_CONFIRMED", "Set confirm_update to true to create a new version."
        )
    except VersionMismatch as mismatch:
        return error_response(
            409,
            "VERSION_MISMATCH",
            "The calibration was changed by another update. Reload and try again.",
            {"current_version": mismatch.current_version},
        )
    return version_out(rule_id, version)
