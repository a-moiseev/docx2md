import json

import pytest
from fastapi.testclient import TestClient

from app import db
from app.admin.auth import check_password, hash_password
from app.api import app
from app.models import Conversion
from tests.conftest import TOKEN

PASSWORD = "очень-длинный-пароль"


@pytest.fixture(autouse=True)
def admin_file(tmp_path, monkeypatch):
    path = tmp_path / "admin.json"
    path.write_text(json.dumps({"users": {"alex": hash_password(PASSWORD, iterations=1000)}}))
    monkeypatch.setattr("app.settings.ADMIN_FILE", str(path))

    async def no_sleep(_):
        pass

    monkeypatch.setattr("app.admin.auth.asyncio.sleep", no_sleep)
    return path


def login(c, user="alex", password=PASSWORD):
    return c.post("/admin/login", data={"username": user, "password": password})


def logged_in():
    c = TestClient(app, follow_redirects=False)
    assert login(c).status_code == 302
    return c


def test_password_hash():
    h = hash_password("секрет", iterations=1000)
    assert h.startswith("pbkdf2_sha256$1000$")
    assert check_password("секрет", h)
    assert not check_password("секрет2", h)
    assert not check_password("секрет", "md5$1$x$y") and not check_password("секрет", "мусор")


def test_requires_login_not_bearer():
    c = TestClient(app, follow_redirects=False)
    r = c.get("/admin/conversion/list")
    assert r.status_code in (302, 303) and "/admin/login" in r.headers["location"]
    # an API Bearer token gives no access to the admin panel
    r = c.get("/admin/conversion/list", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code in (302, 303)


def test_login_page_in_russian():
    r = TestClient(app).get("/admin/login")
    assert r.status_code == 200 and "Имя пользователя" in r.text and "Пароль" in r.text


@pytest.mark.parametrize("user,password", [("alex", "не тот"), ("nobody", PASSWORD), ("", "")])
def test_bad_login(user, password):
    c = TestClient(app, follow_redirects=False)
    assert login(c, user, password).status_code == 400
    assert c.get("/admin/conversion/list").status_code in (302, 303)


def test_no_admin_file(admin_file):
    admin_file.unlink()
    assert login(TestClient(app, follow_redirects=False)).status_code == 400


def test_journal_visible():
    with db.session() as s:
        s.add(
            Conversion(
                request_id="r1", client="n8n", file="CR-2146.docx", status=200, duration_ms=1500
            )
        )
        s.add(
            Conversion(
                request_id="r2",
                client="n8n",
                file="битый.docx",
                status=422,
                duration_ms=3,
                error="Не удалось прочитать docx",
            )
        )
        s.commit()
    c = logged_in()
    r = c.get("/admin/conversion/list")
    assert r.status_code == 200
    assert "Журнал запросов" in r.text and "CR-2146.docx" in r.text and "1.5 с" in r.text
    assert "битый.docx" in c.get("/admin/conversion/list?search=битый").text
    assert "CR-2146.docx" not in c.get("/admin/conversion/list?search=битый").text
    assert c.get("/admin/conversion/details/1").status_code == 200


def test_journal_read_only():
    c = logged_in()
    assert c.get("/admin/conversion/create").status_code in (403, 404)
    assert c.get("/admin/conversion/edit/1").status_code in (403, 404)


def test_removed_admin_logged_out(admin_file):
    c = logged_in()
    assert c.get("/admin/conversion/list").status_code == 200
    admin_file.write_text(json.dumps({"users": {}}))
    assert c.get("/admin/conversion/list").status_code in (302, 303)


def test_admin_pages_not_in_journal():
    logged_in().get("/admin/conversion/list")
    with db.session() as s:
        assert s.query(Conversion).count() == 0
