from unittest.mock import Mock

from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.db.session import get_db


def test_application_starts(client):
    assert client.get("/openapi.json").status_code == 200


def test_liveness(client):
    response = client.get("/health")
    assert response.status_code == 200 and response.json() == {"status": "ok"}


def test_readiness_available(client, override_db):
    db = Mock()
    override_db[get_db] = lambda: db
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "available"}


def test_readiness_unavailable(client, override_db):
    db = Mock()
    db.execute.side_effect = OperationalError("SELECT 1", {}, Exception("connection refused"))
    override_db[get_db] = lambda: db
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503


def test_production_settings_do_not_require_s3_bucket():
    settings = Settings(app_env="production", s3_bucket_name=None)
    assert settings.s3_bucket_name is None


def test_database_dependency_closes_session(monkeypatch):
    db = Mock()
    monkeypatch.setattr("app.db.session.SessionLocal", lambda: db)
    generator = get_db()
    assert next(generator) is db
    generator.close()
    db.close.assert_called_once()
