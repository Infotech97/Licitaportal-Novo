from app.config import settings
from app.ingestor import app
from fastapi.testclient import TestClient


def test_internal_requires_configured_token(monkeypatch):
    monkeypatch.setattr(settings, "internal_token", "")
    response = TestClient(app).post("/internal/ingest?uf=AC")
    assert response.status_code == 503


def test_internal_rejects_invalid_uf_before_database(monkeypatch):
    monkeypatch.setattr(settings, "internal_token", "test")
    response = TestClient(app).post(
        "/internal/ingest?uf=XX", headers={"X-Internal-Token": "test"}
    )
    assert response.status_code == 400


def test_wrong_internal_token(monkeypatch):
    monkeypatch.setattr(settings, "internal_token", "test")
    assert (
        TestClient(app)
        .post("/internal/ingest?uf=AM", headers={"X-Internal-Token": "wrong"})
        .status_code
        == 401
    )


def test_bad_dates_are_400(monkeypatch):
    monkeypatch.setattr(settings, "internal_token", "test")
    response = TestClient(app).post(
        "/internal/ingest?uf=AM&start=bad", headers={"X-Internal-Token": "test"}
    )
    assert response.status_code == 400
