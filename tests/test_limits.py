import asyncio
import io
import zipfile

from PIL import Image

from app import settings
from app.limits import shared_semaphore
from app.steps.describe import Skip, prepare
from tests.conftest import requires_pandoc
from tests.test_convert import post
from tests.test_embeddings import docx_from_md, with_embeds


def bomb_docx(entry_mb: int) -> bytes:
    base = zipfile.ZipFile(io.BytesIO(docx_from_md("Привет\n")))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for it in base.infolist():
            z.writestr(it, base.read(it))
        z.writestr("word/media/zero.bin", b"\0" * (entry_mb << 20))
    return out.getvalue()


@requires_pandoc
def test_zip_bomb_rejected(client):
    r = post(client, bomb_docx(5), describe_images="false")  # 5 MB of zeros compress to ~5 KB
    assert r.status_code == 413 and "compression" in r.json()["detail"]


@requires_pandoc
def test_unzipped_total_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_ZIP_RATIO", 10**9)
    monkeypatch.setattr(settings, "MAX_UNZIPPED_MB", 2)
    r = post(client, bomb_docx(3), describe_images="false")
    assert r.status_code == 413 and "unpacking" in r.json()["detail"]


def test_broken_zip_is_422(client):
    r = post(client, b"PK\x03\x04garbage", describe_images="false")
    assert r.status_code == 422 and "corrupted" in r.json()["detail"]


def test_pixel_bomb_skipped(monkeypatch):
    monkeypatch.setattr(settings, "IMAGE_MAX_PIXELS", 100_000)
    buf = io.BytesIO()
    Image.new("L", (1000, 1000)).save(buf, "PNG")
    try:
        prepare(buf.getvalue())
        raise AssertionError("must be skipped")
    except Skip as e:
        assert "pixels" in str(e)


@requires_pandoc
def test_embeds_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_EMBEDS", 1)
    inner = docx_from_md("Внутри\n")
    doc = with_embeds(docx_from_md("Текст\n"), {"a.docx": inner, "b.docx": inner})
    body = post(client, doc, describe_images="false").json()
    assert "## 📎 Attachment 1: a.docx\n\nВнутри" in body["markdown"]
    assert any("b.docx" in w and "more than 1 attachments" in w for w in body["warnings"])


def test_shared_semaphore_per_loop():
    async def get():
        return shared_semaphore("t", 2), shared_semaphore("t", 2)

    a1, a2 = asyncio.run(get())
    b1, _ = asyncio.run(get())
    assert a1 is a2 and a1 is not b1  # one per process, but a separate one per event loop
