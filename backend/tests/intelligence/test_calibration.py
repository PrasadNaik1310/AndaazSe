from decimal import Decimal

import pytest

from app.models import CalibrationVersion
from app.modules.calibration.service import (
    CalibrationConflict,
    VersionMismatch,
    create_version,
    list_versions,
    match_calibration,
    submit_cue_calibration,
)
from app.modules.cue_detection.service import detect_and_store_cues

from .conftest import make_recording


def _cue(db, recording, phrase):
    return next(c for c in detect_and_store_cues(db, recording.id) if c.phrase == phrase)


def test_detection_is_idempotent(db):
    recording = make_recording(db)
    first = detect_and_store_cues(db, recording.id)
    second = detect_and_store_cues(db, recording.id)
    assert len(first) == len(second) > 0
    assert {c.phrase.lower() for c in first} >= {
        "thoda sa",
        "ek mutthi bhar",
        "chutki bhar",
        "itna",
    }


def test_first_calibration_creates_rule_and_version(db):
    recording = make_recording(db)
    cue = _cue(db, recording, "thoda sa")
    result = submit_cue_calibration(db, cue, "cheeni", Decimal("0.5"), "katori", "sweet")
    assert result.created and result.version.version == 1 and result.version.is_current
    assert result.rule.ingredient_key == "sugar"
    assert cue.status == "CALIBRATED"


def test_same_value_reuses_version_and_different_value_conflicts(db):
    recording = make_recording(db)
    cue = _cue(db, recording, "thoda sa")
    submit_cue_calibration(db, cue, "sugar", Decimal("0.5"), "katori", None)
    again = submit_cue_calibration(db, cue, "sugar", Decimal("0.50"), "katori", None)
    assert not again.created and again.version.version == 1
    with pytest.raises(CalibrationConflict) as info:
        submit_cue_calibration(db, cue, "sugar", Decimal("1"), "katori", None)
    assert info.value.current.version == 1


def test_explicit_update_is_append_only_with_optimistic_concurrency(db):
    recording = make_recording(db)
    cue = _cue(db, recording, "thoda sa")
    rule = submit_cue_calibration(db, cue, "sugar", Decimal("0.25"), "katori", None).rule
    with pytest.raises(VersionMismatch):
        create_version(
            db, rule, Decimal("0.5"), "katori", expected_current_version=7, confirm_update=True
        )
    v2 = create_version(
        db, rule, Decimal("0.5"), "katori", expected_current_version=1, confirm_update=True
    )
    versions = list_versions(db, rule.id)
    assert [(v.version, v.is_current) for v in versions] == [(1, False), (2, True)]
    assert versions[0].quantity == Decimal("0.25")  # history is never overwritten
    assert v2.version == 2


def test_matching_prefers_exact_context_then_context_free(db):
    recording = make_recording(db)
    cue = _cue(db, recording, "thoda sa")
    submit_cue_calibration(db, cue, "sugar", Decimal("0.5"), "katori", None)
    speaker_id = recording.speaker_id
    generic = match_calibration(db, speaker_id, "thoda_sa", "sugar", "tea")
    assert generic is not None and generic.quantity == Decimal("0.5")

    other = make_recording(db, ["chai mein thoda sa cheeni daalo"], speaker=recording.speaker)
    tea_cue = _cue(db, other, "thoda sa")
    submit_cue_calibration(db, tea_cue, "sugar", Decimal("1"), "tsp", "tea")
    specific = match_calibration(db, speaker_id, "thoda_sa", "sugar", "tea")
    assert specific.quantity == Decimal("1") and specific.unit == "tsp"
    assert db.query(CalibrationVersion).count() == 2


def test_calibrations_are_per_speaker(db):
    dadi = make_recording(db)
    submit_cue_calibration(db, _cue(db, dadi, "thoda sa"), "sugar", Decimal("0.5"), "katori", None)
    nani = make_recording(db, speaker_name="Nani")
    assert match_calibration(db, nani.speaker_id, "thoda_sa", "sugar", None) is None
