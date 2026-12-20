"""Speaker calibration: rule matching, conflict detection and append-only versioning.

Calibration key = speaker + phrase_key + ingredient_key + context_key.
Only helper-confirmed values ever become versions; nothing here guesses a quantity.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AmbiguityCue,
    CalibrationProfile,
    CalibrationRule,
    CalibrationVersion,
    Recording,
)
from app.modules import statuses
from app.modules.cue_detection.detector import normalize_ingredient, normalize_phrase
from app.modules.cue_detection.service import cue_context


class CalibrationConflict(Exception):
    def __init__(self, rule: CalibrationRule, current: CalibrationVersion, quantity, unit):
        super().__init__("A different calibration already exists.")
        self.rule = rule
        self.current = current
        self.proposed_quantity = quantity
        self.proposed_unit = unit


class VersionMismatch(Exception):
    def __init__(self, current_version: int | None):
        super().__init__("The current calibration version has changed.")
        self.current_version = current_version


class UpdateNotConfirmed(Exception):
    pass


@dataclass(frozen=True)
class CalibrationResult:
    rule: CalibrationRule
    version: CalibrationVersion
    created: bool  # False when an identical current version was reused


def normalize_context(context_key: str | None) -> str | None:
    if context_key is None:
        return None
    cleaned = context_key.strip().lower().replace(" ", "_")
    return cleaned or None


def get_or_create_profile(db: Session, speaker_id: uuid.UUID) -> CalibrationProfile:
    profile = db.scalar(
        select(CalibrationProfile).where(CalibrationProfile.speaker_id == speaker_id)
    )
    if profile is None:
        profile = CalibrationProfile(speaker_id=speaker_id)
        db.add(profile)
        db.flush()
    return profile


def find_rule(
    db: Session,
    speaker_id: uuid.UUID,
    phrase_key: str,
    ingredient_key: str,
    context_key: str | None,
) -> CalibrationRule | None:
    stmt = (
        select(CalibrationRule)
        .join(CalibrationProfile, CalibrationRule.profile_id == CalibrationProfile.id)
        .where(
            CalibrationProfile.speaker_id == speaker_id,
            CalibrationRule.phrase_key == phrase_key,
            CalibrationRule.ingredient_key == ingredient_key,
        )
    )
    if context_key is None:
        stmt = stmt.where(CalibrationRule.context_key.is_(None))
    else:
        stmt = stmt.where(CalibrationRule.context_key == context_key)
    return db.scalar(stmt)


def current_version(db: Session, rule_id: uuid.UUID) -> CalibrationVersion | None:
    return db.scalar(
        select(CalibrationVersion).where(
            CalibrationVersion.rule_id == rule_id, CalibrationVersion.is_current.is_(True)
        )
    )


def match_calibration(
    db: Session,
    speaker_id: uuid.UUID,
    phrase_key: str,
    ingredient_key: str | None,
    context_key: str | None,
) -> CalibrationVersion | None:
    """Most specific current version: exact context first, then the context-free rule."""
    if not ingredient_key:
        return None
    candidates = [context_key, None] if context_key is not None else [None]
    for ctx in candidates:
        rule = find_rule(db, speaker_id, phrase_key, ingredient_key, ctx)
        if rule is not None:
            version = current_version(db, rule.id)
            if version is not None:
                return version
    return None


def _same_value(version: CalibrationVersion, quantity: Decimal | None, unit: str | None) -> bool:
    same_qty = (version.quantity is None and quantity is None) or (
        version.quantity is not None
        and quantity is not None
        and Decimal(version.quantity) == Decimal(quantity)
    )
    return same_qty and (version.unit or None) == (unit or None)


def _append_version(
    db: Session, rule: CalibrationRule, quantity: Decimal | None, unit: str | None
) -> CalibrationVersion:
    previous = current_version(db, rule.id)
    if previous is not None:
        previous.is_current = False
        db.flush()  # clear the partial unique index before inserting the new current row
    next_number = (
        db.scalar(
            select(func.max(CalibrationVersion.version)).where(
                CalibrationVersion.rule_id == rule.id
            )
        )
        or 0
    ) + 1
    version = CalibrationVersion(
        rule_id=rule.id, version=next_number, quantity=quantity, unit=unit, is_current=True
    )
    db.add(version)
    db.flush()
    return version


def _resolve_matching_cues(db: Session, rule: CalibrationRule, version: CalibrationVersion) -> None:
    """Mark every unresolved cue of this speaker that maps to the same key as calibrated."""
    speaker_id = rule.profile.speaker_id
    cues = db.scalars(
        select(AmbiguityCue)
        .join(Recording, AmbiguityCue.recording_id == Recording.id)
        .where(Recording.speaker_id == speaker_id, AmbiguityCue.status == statuses.CUE_UNRESOLVED)
    )
    for cue in cues:
        if normalize_phrase(cue.phrase) != rule.phrase_key:
            continue
        ctx = cue_context(cue)
        if ctx.ingredient != rule.ingredient_key:
            continue
        if rule.context_key is not None and ctx.context_key != rule.context_key:
            continue
        cue.calibration_version_id = version.id
        cue.status = statuses.CUE_CALIBRATED


def submit_cue_calibration(
    db: Session,
    cue: AmbiguityCue,
    ingredient: str,
    quantity: Decimal | None,
    unit: str | None,
    context_key: str | None,
) -> CalibrationResult:
    """Helper confirms what the cook meant for this cue. Raises CalibrationConflict on a
    different existing value; the client must then call create_version explicitly."""
    speaker_id = cue.recording.speaker_id
    phrase_key = normalize_phrase(cue.phrase)
    ingredient_key = normalize_ingredient(ingredient)
    context_key = normalize_context(context_key)

    rule = find_rule(db, speaker_id, phrase_key, ingredient_key, context_key)
    created = False
    if rule is None:
        profile = get_or_create_profile(db, speaker_id)
        rule = CalibrationRule(
            profile_id=profile.id,
            phrase_key=phrase_key,
            ingredient_key=ingredient_key,
            context_key=context_key,
        )
        db.add(rule)
        db.flush()
        version = _append_version(db, rule, quantity, unit)
        created = True
    else:
        version = current_version(db, rule.id)
        if version is None:
            version = _append_version(db, rule, quantity, unit)
            created = True
        elif not _same_value(version, quantity, unit):
            db.rollback()
            raise CalibrationConflict(rule, version, quantity, unit)

    cue.calibration_version_id = version.id
    cue.status = statuses.CUE_CALIBRATED
    _resolve_matching_cues(db, rule, version)
    db.commit()
    db.refresh(version)
    return CalibrationResult(rule, version, created)


def create_version(
    db: Session,
    rule: CalibrationRule,
    quantity: Decimal | None,
    unit: str | None,
    expected_current_version: int | None,
    confirm_update: bool,
) -> CalibrationVersion:
    """Explicit update after a conflict. Old versions stay; recipes keep their pinned version."""
    if not confirm_update:
        raise UpdateNotConfirmed()
    current = current_version(db, rule.id)
    current_number = current.version if current else None
    if current_number != expected_current_version:
        raise VersionMismatch(current_number)
    version = _append_version(db, rule, quantity, unit)
    _resolve_matching_cues(db, rule, version)
    db.commit()
    db.refresh(version)
    return version


def list_versions(db: Session, rule_id: uuid.UUID) -> list[CalibrationVersion]:
    return list(
        db.scalars(
            select(CalibrationVersion)
            .where(CalibrationVersion.rule_id == rule_id)
            .order_by(CalibrationVersion.version)
        )
    )


def list_current_rules(
    db: Session, speaker_id: uuid.UUID
) -> list[tuple[CalibrationRule, CalibrationVersion]]:
    rows = db.execute(
        select(CalibrationRule, CalibrationVersion)
        .join(CalibrationProfile, CalibrationRule.profile_id == CalibrationProfile.id)
        .join(CalibrationVersion, CalibrationVersion.rule_id == CalibrationRule.id)
        .where(CalibrationProfile.speaker_id == speaker_id, CalibrationVersion.is_current.is_(True))
        .order_by(CalibrationRule.phrase_key, CalibrationRule.ingredient_key)
    )
    return [(r, v) for r, v in rows]
