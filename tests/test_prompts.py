import pytest

from app.prompts import DESCRIBE_IMAGE_VERSION, load_prompt


def test_default_prompt():
    p = load_prompt()
    assert DESCRIBE_IMAGE_VERSION == "v1"
    for section in ("**Тип:**", "**Текст:**", "**Пометки:**", "**Суть:**"):
        assert section in p
    assert "ЦЕЛИКОМ" in p


def test_unknown_version():
    with pytest.raises(FileNotFoundError):
        load_prompt(version="v999")


# --- версии в БД ---

import re  # noqa: E402

from sqlalchemy import select  # noqa: E402

from app import db  # noqa: E402
from app.models import Prompt  # noqa: E402
from app.prompts import active_prompt, create_version, make_default, seed  # noqa: E402
from tests.test_admin import admin_file, logged_in  # noqa: E402, F401

NEW_TEXT = "Опиши картинку очень подробно, особенно таблицы."


def versions():
    with db.session() as s:
        return s.scalars(select(Prompt).order_by(Prompt.version)).all()


def test_seeded_from_file():
    (p,) = versions()
    assert (p.label, p.is_default, p.text) == ("describe_image.v1", True, load_prompt())
    seed()  # повторный старт — без дублей
    assert len(versions()) == 1
    assert active_prompt().label == "describe_image.v1"


def test_new_version_and_default():
    p = create_version(NEW_TEXT, "подробнее", "alex")
    assert p.version == 2 and not p.is_default
    assert active_prompt().label == "describe_image.v1"  # пока не основная
    make_default(p.id)
    assert active_prompt() == type(active_prompt())("describe_image.v2", NEW_TEXT)
    assert [x.is_default for x in versions()] == [False, True]


@pytest.mark.parametrize("text", ["коротко", ""])
def test_too_short(text):
    with pytest.raises(ValueError, match="короткий"):
        create_version(text, None, None)


def test_same_text_rejected():
    with pytest.raises(ValueError, match="совпадает"):
        create_version(load_prompt() + "\r\n", None, None)


def test_fallback_to_file_when_db_broken(monkeypatch):
    def boom():
        raise RuntimeError("нет БД")

    monkeypatch.setattr("app.db.session", boom)
    assert active_prompt().label == "describe_image.v1"


def test_api_uses_default_version(client, make_docx, tmp_path, monkeypatch):
    from PIL import Image

    from tests.conftest import FakeDescriber
    from tests.test_convert import post

    seen = []

    class Capturing(FakeDescriber):
        async def describe(self, image, media_type, prompt, context, model):
            seen.append(prompt)
            return await super().describe(image, media_type, prompt, context, model)

    monkeypatch.setattr("app.api.get_describer", lambda provider: Capturing())
    make_default(create_version(NEW_TEXT, None, None).id)
    img = tmp_path / "a.png"
    Image.new("RGB", (200, 200), "red").save(img)
    r = post(client, make_docx(f"текст\n\n![]({img})\n"))
    assert r.json()["prompt_version"] == "describe_image.v2"
    assert seen == [NEW_TEXT]
    from app.models import Conversion

    with db.session() as s:
        assert s.scalars(select(Conversion.prompt_version)).one() == "describe_image.v2"


def test_admin_list_and_details():
    c = logged_in()
    assert "describe_image" in c.get("/admin/prompt/list").text
    details = c.get(f"/admin/prompt/details/{versions()[0].id}").text
    assert "<pre" in details and "ЦЕЛИКОМ" in details


def test_admin_new_version_prefilled_and_saved():
    c = logged_in()
    form = c.get("/admin/prompts/new").text
    assert "describe_image.v1" in form and "ЦЕЛИКОМ" in form  # текст основной для правки
    r = c.post(
        "/admin/prompts/new", data={"text": NEW_TEXT, "comment": "тест", "make_default": "1"}
    )
    assert r.status_code == 302 and "/admin/prompt/details/" in r.headers["location"]
    assert active_prompt().label == "describe_image.v2"
    assert versions()[1].created_by == "alex"


def test_admin_new_version_error():
    r = logged_in().post("/admin/prompts/new", data={"text": "мало"})
    assert r.status_code == 200 and "alert-danger" in r.text
    assert len(versions()) == 1


def test_admin_text_html_escaped():
    p = create_version("<script>alert(1)</script> " + NEW_TEXT, None, None)
    details = logged_in().get(f"/admin/prompt/details/{p.id}").text
    assert "<script>alert(1)" not in details and "&lt;script&gt;" in details


def test_admin_make_default_action():
    p = create_version(NEW_TEXT, None, None)
    r = logged_in().get(f"/admin/prompt/action/make-default?pks={p.id}")
    assert r.status_code == 302 and active_prompt().label == "describe_image.v2"


def test_admin_make_default_needs_exactly_one():
    p = create_version(NEW_TEXT, None, None)
    logged_in().get(f"/admin/prompt/action/make-default?pks=1,{p.id}")
    assert active_prompt().label == "describe_image.v1"


def test_admin_cannot_change_text():
    c = logged_in()
    pid = versions()[0].id
    page = c.get(f"/admin/prompt/edit/{pid}").text
    assert 'name="text"' not in page
    c.post(f"/admin/prompt/edit/{pid}", data={"comment": "новый", "text": "взлом"})
    p = versions()[0]
    assert p.comment == "новый" and p.text == load_prompt()


def test_prompt_pages_require_login():
    from fastapi.testclient import TestClient

    from app.api import app

    c = TestClient(app, follow_redirects=False)
    assert c.post("/admin/prompts/new", data={"text": NEW_TEXT * 2}).status_code in (302, 303)
    assert len(versions()) == 1
