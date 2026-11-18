from app import settings
from tests.conftest import requires_pandoc

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def post(client, data: bytes, name: str = "tz.docx"):
    return client.post("/v1/convert", files={"file": (name, data, DOCX)})


@requires_pandoc
def test_structure_kept(client, make_docx):
    md = "# Раздел\n\nТекст ~~отменено~~ **важно**\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
    r = post(client, make_docx(md))
    assert r.status_code == 200, r.text
    out = r.json()["markdown"]
    assert "# Раздел" in out
    assert "~~отменено~~" in out
    assert "**важно**" in out
    assert "| a   | b   |" in out or "| a | b |" in out


def test_wrong_extension(client):
    assert post(client, b"PK\x03\x04", name="tz.pdf").status_code == 415


def test_not_zip(client):
    assert post(client, b"hello").status_code == 415


@requires_pandoc
def test_broken_docx(client):
    assert post(client, b"PK\x03\x04garbage").status_code == 422


def test_too_big(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 0)
    assert post(client, b"PK\x03\x04x").status_code == 413
