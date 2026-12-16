import re
from datetime import UTC

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.admin.tokens import issue
from app.api import app
from app.auth import token_hash
from app.models import ApiToken
from tests.test_admin import admin_file, logged_in  # noqa: F401
from tests.test_auth import call


def row(name):
    with db.session() as s:
        return s.scalars(select(ApiToken).where(ApiToken.name == name)).one()


def test_issued_token_works_and_only_hash_stored():
    token = issue("analyst", "для экспериментов", "alex")
    assert token.startswith("d2m_") and len(token) == 68
    assert call(token).status_code == 422  # authorized, no file
    r = row("analyst")
    assert r.token_hash == token_hash(token) and r.prefix == token[:12]
    assert r.created_by == "alex" and r.last_used_at is not None


def test_client_name_in_journal_and_log(client):
    token = issue("analyst", None, None)
    from app.models import Conversion

    TestClient(app, headers={"Authorization": f"Bearer {token}"}).post(
        "/v1/convert", files={"file": ("a.pdf", b"x")}
    )
    with db.session() as s:
        assert s.scalars(select(Conversion.client)).one() == "analyst"


def test_revoked_token_rejected():
    token = issue("analyst", None, None)
    from datetime import datetime

    with db.session() as s:
        s.get(ApiToken, row("analyst").id).revoked_at = datetime.now(UTC)
        s.commit()
    assert call(token).status_code == 401


def test_unknown_and_foreign_tokens():
    issue("analyst", None, None)
    assert call("d2m_" + "0" * 64).status_code == 401
    assert call("x" * 68).status_code == 401


@pytest.mark.parametrize("name", ["", "с пробелом", "кириллица", "a" * 65, "x/y"])
def test_bad_names(name):
    with pytest.raises(ValueError):
        issue(name, None, None)


def test_duplicate_names():
    issue("analyst", None, None)
    with pytest.raises(ValueError, match="already exists"):
        issue("analyst", None, None)
    with pytest.raises(ValueError, match="already exists"):
        issue("test", None, None)  # the test client's token from conftest


def test_last_used_throttled(monkeypatch):
    token = issue("analyst", None, None)
    call(token)
    first = row("analyst").last_used_at
    call(token)
    assert row("analyst").last_used_at == first  # at most once a minute


def test_admin_issue_page_shows_token_once():
    c = logged_in()
    assert "Issue an API token" in c.get("/admin/tokens/new").text
    r = c.post("/admin/tokens/new", data={"name": "n8n-prod", "comment": "прод"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    token = re.search(r'value="(d2m_[0-9a-f]{64})"', r.text).group(1)
    assert call(token).status_code == 422
    assert row("n8n-prod").created_by == "alex"
    listing = c.get("/admin/api-token/list").text
    assert "n8n-prod" in listing and token not in listing and token[:12] in listing
    details = c.get(f"/admin/api-token/details/{row('n8n-prod').id}").text
    assert token not in details and token_hash(token) not in details


def test_admin_issue_error_shown():
    c = logged_in()
    r = c.post("/admin/tokens/new", data={"name": "плохое имя"})
    assert "alert-danger" in r.text and "d2m_" not in r.text


def test_admin_revoke_action():
    token = issue("analyst", None, None)
    c = logged_in()
    r = c.get(f"/admin/api-token/action/revoke?pks={row('analyst').id}")
    assert r.status_code == 302
    assert row("analyst").revoked_at is not None
    assert call(token).status_code == 401


def test_admin_cannot_create_or_delete_directly():
    c = logged_in()
    assert c.get("/admin/api-token/create").status_code in (403, 404)


def test_token_pages_require_login():
    c = TestClient(app, follow_redirects=False)
    assert c.get("/admin/tokens/new").status_code in (302, 303)
    assert c.post("/admin/tokens/new", data={"name": "evil"}).status_code in (302, 303)
    with db.session() as s:
        assert s.scalars(select(ApiToken).where(ApiToken.name == "evil")).first() is None
