from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.api import app
from app.models import Conversion
from tests.conftest import requires_pandoc
from tests.test_convert import post


def rows():
    with db.session() as s:
        return s.scalars(select(Conversion).order_by(Conversion.id)).all()


@requires_pandoc
def test_success_logged_without_content(client, make_docx):
    r = post(client, make_docx("# Секретный раздел\n\nтекст ТЗ\n"), describe_images="false")
    (row,) = rows()
    assert row.status == 200 and row.client == "test" and row.file == "tz.docx"
    assert row.request_id == r.headers["x-request-id"]
    assert row.duration_ms >= 0 and row.convert_ms >= 0 and row.md_chars > 0
    assert row.describe_images is False and row.model is None
    values = " ".join(str(getattr(row, c.name)) for c in Conversion.__table__.columns)
    assert "Секретный" not in values  # document text never reaches the DB


@requires_pandoc
def test_llm_usage_logged(client, make_docx, tmp_path):
    from PIL import Image

    img = tmp_path / "a.png"
    Image.new("RGB", (200, 200), "red").save(img)
    post(client, make_docx(f"текст\n\n![]({img})\n"))
    (row,) = rows()
    assert (row.provider, row.model, row.images, row.described) == ("fake", "fake-1", 1, 1)
    assert row.input_tokens == 10 and row.output_tokens == 5
    assert row.prompt_version.startswith("describe_image.")


def test_error_logged(client):
    post(client, b"hello")
    (row,) = rows()
    assert row.status == 415 and row.error == "File does not look like a .docx"


def test_warnings_logged(client, monkeypatch):
    async def fake_convert(raw, workdir):
        return "md", ["attachment 1 (a.bin): format .bin is not supported"]

    monkeypatch.setattr("app.api.convert_docx", fake_convert)
    post(client, b"PK\x03\x04x", describe_images="false")
    assert rows()[0].warnings == ["attachment 1 (a.bin): format .bin is not supported"]


def test_unauthorized_and_health_not_logged():
    c = TestClient(app)
    c.post("/v1/convert", headers={"Authorization": "Bearer " + "x" * 40})
    c.get("/health")
    assert rows() == []


def test_db_failure_does_not_break_request(client, monkeypatch):
    def boom():
        raise RuntimeError("БД недоступна")

    monkeypatch.setattr("app.journal.db", type("DB", (), {"session": staticmethod(boom)}))
    assert post(client, b"hello").status_code == 415


def test_no_warnings_is_sql_null(client):
    post(client, b"hello")
    with db.engine().connect() as c:
        assert c.exec_driver_sql("select warnings is null from conversion").scalar() == 1
