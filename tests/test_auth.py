from datetime import UTC

import pytest
from fastapi.testclient import TestClient

from app.api import app
from tests.conftest import TOKEN


def call(token=None, header=None):
    headers = {"Authorization": header or f"Bearer {token}"} if (token or header) else {}
    # empty multipart: with a token it reaches validation (422), without one it is cut off earlier
    return TestClient(app).post("/v1/convert", headers=headers)


def test_no_token():
    r = call()
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("header", [f"Basic {TOKEN}", "Bearer ", TOKEN, f"Bearer {TOKEN}x"])
def test_bad_header(header):
    assert call(header=header).status_code == 401


def test_valid_token():
    assert call(TOKEN).status_code == 422  # authorized, no file
    assert call(header=f"bearer {TOKEN}").status_code == 422  # the scheme is case-insensitive


def test_rejected_before_body_read():
    """Without a token the body is not read: a huge upload is rejected at once."""

    def body():
        yield b"x" * 1024
        raise AssertionError("the body must not be read")

    r = TestClient(app).post(
        "/v1/convert", content=body(), headers={"Content-Type": "multipart/form-data; boundary=b"}
    )
    assert r.status_code == 401


def test_health_and_unknown_paths():
    c = TestClient(app)
    assert c.get("/health").status_code == 200
    assert c.get("/docs").status_code == 401  # not in the public list
    assert (
        TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}).get("/docs").status_code
        == 404
    )  # /docs are off by default


def test_revoked_token():
    from datetime import datetime

    from sqlalchemy import update

    from app import db
    from app.models import ApiToken

    with db.session() as s:
        s.execute(update(ApiToken).values(revoked_at=datetime.now(UTC)))
        s.commit()
    assert call(TOKEN).status_code == 401


def test_db_down_is_503(monkeypatch):
    def boom():
        raise RuntimeError("БД недоступна")

    monkeypatch.setattr("app.auth.db.session", boom)
    assert call(TOKEN).status_code == 503


def test_client_name_logged(caplog):
    with caplog.at_level("INFO", logger="docx2md"):
        TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}).post(
            "/v1/convert", files={"file": ("a.pdf", b"x")}
        )
    (rec,) = [r for r in caplog.records if r.getMessage().startswith("POST /v1/convert")]
    assert rec.fields["client"] == "test"
    assert TOKEN not in caplog.text
