import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def override_db():
    yield app.dependency_overrides
    app.dependency_overrides.clear()
