from fastapi.testclient import TestClient

from app.api import app


def test_health():
    r = TestClient(app).get("/health")  # no token
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
