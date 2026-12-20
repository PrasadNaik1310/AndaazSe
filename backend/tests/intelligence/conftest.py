"""SQLite-backed fixtures so the recipe-intelligence tests run without PostgreSQL."""

import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.endpoints.calibration import router as calibration_router
from app.api.v1.endpoints.cues import router as cues_router
from app.api.v1.endpoints.recipes import get_session_factory
from app.api.v1.endpoints.recipes import router as recipes_router
from app.db.base import Base
from app.db.session import get_db
from app.models import CalibrationVersion, Recording, Speaker, TranscriptSegment


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    # The "one current version per rule" index is partial on PostgreSQL; mirror it on SQLite.
    index = next(
        i
        for i in CalibrationVersion.__table__.indexes
        if i.name == "uq_calibration_versions_current"
    )
    index.dialect_kwargs["sqlite_where"] = text("is_current = 1")
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def db(session_factory):
    session = session_factory()
    yield session
    session.close()


@pytest.fixture
def api(session_factory):
    app = FastAPI()
    prefix = "/api/v1"
    for r in (cues_router, calibration_router, recipes_router):
        app.include_router(r, prefix=prefix)

    def _db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    return TestClient(app)


GAJAR_HALWA = [
    "Aaj hum gajar ka halwa banayenge, sardiyon mein sabse accha lagta hai.",
    "Kadhai mein do chammach ghee garam karo.",
    "Ab ek kilo gajar kaddukas karke daal do aur bhuno.",
    "Phir 1 litre doodh daalo aur pakao jab tak gajar naram na ho jaye.",
    "Beta dhyan se, haan.",
    "Ab thoda sa cheeni daalo, apne swaad anusaar.",
    "Ek mutthi bhar kaju aur chutki bhar elaichi daal do.",
    "Itna khoya daal ke milao jab tak ghee chhodne lage.",
]


def make_recording(db, lines=GAJAR_HALWA, speaker_name="Dadi", speaker=None):
    speaker = speaker or Speaker(display_name=speaker_name)
    db.add(speaker)
    db.flush()
    recording = Recording(
        speaker_id=speaker.id, s3_key=f"audio/{uuid.uuid4()}.m4a", status="COMPLETED"
    )
    db.add(recording)
    db.flush()
    for i, line in enumerate(lines):
        db.add(
            TranscriptSegment(
                recording_id=recording.id,
                start_ms=i * 5000,
                end_ms=i * 5000 + 4500,
                original_text=line,
            )
        )
    db.commit()
    return recording
