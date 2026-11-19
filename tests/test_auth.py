import json
import os

import pytest
from fastapi.testclient import TestClient

from app.api import app
from tests.conftest import TOKEN

OTHER = "o" * 40


def call(token=None, header=None):
    headers = {"Authorization": header or f"Bearer {token}"} if (token or header) else {}
    # пустой multipart: с токеном дойдёт до валидации (422), без — отсечётся раньше
    return TestClient(app).post("/v1/convert", headers=headers)


def test_no_token():
    r = call()
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("header", [f"Basic {TOKEN}", "Bearer ", TOKEN, f"Bearer {TOKEN}x"])
def test_bad_header(header):
    assert call(header=header).status_code == 401


def test_valid_token():
    assert call(TOKEN).status_code == 422  # прошли авторизацию, нет файла
    assert call(header=f"bearer {TOKEN}").status_code == 422  # схема без учёта регистра


def test_rejected_before_body_read():
    """Без токена тело не читается: огромная загрузка отклоняется сразу."""

    def body():
        yield b"x" * 1024
        raise AssertionError("тело читать не должны")

    r = TestClient(app).post(
        "/v1/convert", content=body(), headers={"Content-Type": "multipart/form-data; boundary=b"}
    )
    assert r.status_code == 401


def test_health_and_unknown_paths():
    c = TestClient(app)
    assert c.get("/health").status_code == 200
    assert c.get("/docs").status_code == 401  # не в списке открытых
    assert (
        TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}).get("/docs").status_code
        == 404
    )  # /docs выключены по умолчанию


def test_reload_without_restart(tokens_file):
    assert call(OTHER).status_code == 401
    tokens_file.write_text(json.dumps({"test": TOKEN, "n8n": OTHER}))
    os.utime(tokens_file, ns=(1, 1))  # гарантированно новый mtime
    assert call(OTHER).status_code == 422
    tokens_file.write_text(json.dumps({"n8n": OTHER}))
    os.utime(tokens_file, ns=(2, 2))
    assert call(TOKEN).status_code == 401  # отозванный токен больше не работает


def test_missing_file_only_db_tokens(tokens_file):
    """Файла нет — токены из него не работают, но сервис не падает в 503: есть токены из БД."""
    tokens_file.unlink()
    assert call(TOKEN).status_code == 401


@pytest.mark.parametrize(
    "content",
    ["not json", "[]", "{}", json.dumps({"x": "short"}), json.dumps({"a": TOKEN, "b": TOKEN})],
)
def test_bad_file_fails_closed(tokens_file, content):
    tokens_file.write_text(content)
    os.utime(tokens_file, ns=(3, 3))
    assert call(TOKEN).status_code == 503


def test_client_name_logged(caplog):
    with caplog.at_level("INFO", logger="docx2md"):
        TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}).post(
            "/v1/convert", files={"file": ("a.pdf", b"x")}
        )
    (rec,) = [r for r in caplog.records if r.getMessage().startswith("POST /v1/convert")]
    assert rec.fields["client"] == "test"
    assert TOKEN not in caplog.text
