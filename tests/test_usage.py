import json
from datetime import UTC, datetime, timedelta

import pytest

from app import db
from app.admin.usage import usage_report
from app.models import Conversion
from tests.test_admin import admin_file, logged_in  # noqa: F401 — login fixture

NOW = datetime(2026, 11, 19, 12, tzinfo=UTC)


def add(days_ago=0, client="n8n", model="claude-haiku-5-5", status=200, inp=1000, out=100, img=2):
    with db.session() as s:
        s.add(
            Conversion(
                created_at=NOW - timedelta(days=days_ago),
                request_id="r",
                client=client,
                file="a.docx",
                status=status,
                duration_ms=2000,
                model=model,
                images=img if model else None,
                described=img if model else None,
                failed=0 if model else None,
                input_tokens=inp if model else None,
                output_tokens=out if model else None,
            )
        )
        s.commit()


@pytest.fixture
def seeded():
    add()
    add(days_ago=1, inp=3000, out=300)
    add(client="analyst", model="gpt-6-luna", inp=500, out=50, img=1)
    add(model=None, status=422)  # no LLM, an error
    add(days_ago=40)  # outside 30 days


def test_totals(seeded):
    r = usage_report(30, NOW)
    t = r.total
    assert (t.requests, t.errors, t.images, t.described) == (4, 1, 5, 5)
    assert (t.input_tokens, t.output_tokens) == (4500, 450)
    assert t.avg_ms == 2000 and t.cost is None and not r.has_prices


def test_by_client_model(seeded):
    rows = {x.key: x for x in usage_report(30, NOW).by_client_model}
    assert rows[("n8n", "claude-haiku-5-5")].input_tokens == 4000
    assert rows[("n8n", "claude-haiku-5-5")].requests == 2
    assert rows[("analyst", "gpt-6-luna")].images == 1
    assert rows[("n8n", "без LLM")].errors == 1


def test_by_day(seeded):
    days = {x.key[0]: x for x in usage_report(30, NOW).by_day}
    assert days["2026-11-19"].requests == 3 and days["2026-11-18"].input_tokens == 3000
    assert list(days) == sorted(days, reverse=True)


def test_period(seeded):
    assert (
        usage_report(1, NOW + timedelta(minutes=1)).total.requests == 3
    )  # yesterday's is out of range
    assert usage_report(90, NOW).total.requests == 5


def test_prices(seeded, monkeypatch):
    monkeypatch.setattr(
        "app.settings.LLM_PRICES",
        json.dumps({"claude-haiku-5-5": [1, 5], "gpt-6-luna": [0.1, 0.5]}),
    )
    r = usage_report(30, NOW)
    rows = {x.key: x for x in r.by_client_model}
    assert rows[("n8n", "claude-haiku-5-5")].cost == pytest.approx((4000 * 1 + 400 * 5) / 1e6)
    assert rows[("n8n", "без LLM")].cost is None
    assert r.total.cost == pytest.approx(0.006 + (500 * 0.1 + 50 * 0.5) / 1e6)
    days = {x.key[0]: x for x in r.by_day}
    assert days["2026-11-18"].cost == pytest.approx((3000 + 300 * 5) / 1e6)


def test_bad_prices_ignored(monkeypatch):
    monkeypatch.setattr("app.settings.LLM_PRICES", "не json")
    assert not usage_report(30, NOW).has_prices


def test_page(seeded):
    c = logged_in()
    r = c.get("/admin/usage?days=90")
    assert r.status_code == 200
    assert "По клиентам и моделям" in r.text and "gpt-6-luna" in r.text and "LLM_PRICES" in r.text
    assert c.get("/admin/usage?days=abc").status_code == 200  # garbage → 30 days


def test_page_requires_login():
    from fastapi.testclient import TestClient

    from app.api import app

    assert TestClient(app, follow_redirects=False).get("/admin/usage").status_code in (302, 303)
