import subprocess

from app import settings
from tests.conftest import requires_pandoc

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def post(client, data: bytes, name: str = "tz.docx", **form):
    return client.post("/v1/convert", files={"file": (name, data, DOCX)}, data=form)


def post_md(client, md: str) -> str:
    """markdown → docx (pandoc) → /v1/convert → markdown."""
    out = subprocess.run(
        ["pandoc", "-f", "markdown", "-t", "docx", "-o", "-"],
        input=md.encode(),
        capture_output=True,
        check=True,
    ).stdout
    r = post(client, out)
    assert r.status_code == 200, r.text
    return r.json()["markdown"]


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


@requires_pandoc
def test_comments_readable(client):
    # docx с комментарием и ответом собираем через pandoc из его же разметки
    md = (
        '[Вопрос]{.comment-start id="1" author="Аня" date="2026-02-18T10:00:00Z"}'
        '[Ответ | да]{.comment-start id="2" author="Боря" date="2026-02-19T10:00:00Z"}'
        "Группа продажи"
        '[]{.comment-end id="2"}[]{.comment-end id="1"}\n'
    )
    out = post_md(client, md)
    assert "comment-start" not in out and "comment-end" not in out
    assert (
        "Группа продажи [💬 Аня, 2026-02-18: Вопрос] [💬 Боря, 2026-02-19: Ответ &#124; да]" in out
    )


@requires_pandoc
def test_comment_utf8_kept(client):
    md = '[Рендер  по\nкатегориям]{.comment-start id="1" author="А"}Текст[]{.comment-end id="1"}\n'
    assert "[💬 А: Рендер по категориям]" in post_md(client, md)


@requires_pandoc
def test_comment_in_html_table(client):
    # сложная таблица (список в ячейке) выводится HTML-кодом, комментарий не должен пропасть
    md = (
        "+------+------+\n| a    | b    |\n+======+======+\n"
        '| - q  | w[c]{.comment-start id="1" author="А"}x[]{.comment-end id="1"} |\n'
        "| - z  |      |\n+------+------+\n"
    )
    out = post_md(client, md)
    assert "<table" in out
    assert "[💬 А: c]" in out
