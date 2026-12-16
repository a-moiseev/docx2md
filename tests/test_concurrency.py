import asyncio

import pytest

from app import settings
from app.limits import Busy, convert_slot
from tests.test_convert import post


def test_slots_and_queue(monkeypatch):
    monkeypatch.setattr(settings, "CONVERT_CONCURRENCY", 2)
    monkeypatch.setattr(settings, "CONVERT_QUEUE", 1)

    async def scenario():
        running, peak = 0, 0
        release = asyncio.Event()

        async def job():
            nonlocal running, peak
            async with convert_slot():
                running += 1
                peak = max(peak, running)
                await release.wait()
                running -= 1

        tasks = [asyncio.create_task(job()) for _ in range(3)]  # 2 running, 1 waiting
        await asyncio.sleep(0)
        with pytest.raises(Busy):  # the fourth exceeds the queue
            async with convert_slot():
                pass
        release.set()
        await asyncio.gather(*tasks)
        async with convert_slot():  # slots are free again
            pass
        return peak

    assert asyncio.run(scenario()) == 2


def test_busy_is_503(client, monkeypatch):
    monkeypatch.setattr(settings, "CONVERT_CONCURRENCY", 0)
    monkeypatch.setattr(settings, "CONVERT_QUEUE", 0)
    r = post(client, b"PK\x03\x04x", describe_images="false")
    assert r.status_code == 503 and r.headers["retry-after"] == "10"
    assert r.headers["x-request-id"]


def test_upload_copied_in_chunks(client, monkeypatch):
    """The file is read in UPLOAD_CHUNK_KB chunks and reaches conversion intact."""
    from starlette.datastructures import UploadFile

    monkeypatch.setattr(settings, "UPLOAD_CHUNK_KB", 1)
    sizes, saved = [], {}
    orig_read = UploadFile.read

    async def read(self, size=-1):
        sizes.append(size)
        return await orig_read(self, size)

    async def fake_convert(raw, workdir):
        saved["data"] = raw.read_bytes()
        return "md", []

    monkeypatch.setattr(UploadFile, "read", read)
    monkeypatch.setattr("app.api.convert_docx", fake_convert)
    data = b"PK\x03\x04" + bytes(range(256)) * 20  # ~5 KB
    r = post(client, data, describe_images="false")
    assert r.status_code == 200
    assert saved["data"] == data
    assert sizes and all(s == 1024 for s in sizes)  # never "read everything"


def test_upload_limit_while_copying(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 0)  # any non-empty file exceeds the limit
    assert post(client, b"PK\x03\x04x", describe_images="false").status_code == 413


def test_empty_file(client):
    assert post(client, b"", describe_images="false").status_code == 415
