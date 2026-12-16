"""Limits for untrusted input and shared concurrency limits."""

import asyncio
import io
import zipfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from weakref import WeakKeyDictionary

from app import settings

MB = 1024 * 1024


class UnsafeDocument(Exception):
    """Document rejected before processing (looks like a zip bomb or is too large)."""


def check_zip(source: Path | bytes) -> None:
    """Checks archive headers before extracting. zipfile never returns more than the header's
    file_size, so checking the headers is enough."""
    f = io.BytesIO(source) if isinstance(source, bytes) else source
    infos = zipfile.ZipFile(f).infolist()  # a broken archive -> BadZipFile: not unsafe, a 422
    if len(infos) > settings.MAX_ZIP_ENTRIES:
        raise UnsafeDocument(f"too many files in the archive: {len(infos)}")
    total = 0
    for i in infos:
        total += i.file_size
        if i.file_size > settings.MAX_ZIP_ENTRY_MB * MB:
            raise UnsafeDocument(f"archive member too large: {i.filename}")
        if i.file_size > MB and i.file_size > settings.MAX_ZIP_RATIO * max(i.compress_size, 1):
            raise UnsafeDocument(f"suspiciously high compression ratio: {i.filename}")
    if total > settings.MAX_UNZIPPED_MB * MB:
        raise UnsafeDocument(f"more than {settings.MAX_UNZIPPED_MB} MB after unpacking")


_semaphores: dict[str, WeakKeyDictionary] = {}


def shared_semaphore(name: str, size: int) -> asyncio.Semaphore:
    """Process-wide semaphore (one per event loop: tests run several)."""
    loop = asyncio.get_running_loop()
    per_loop = _semaphores.setdefault(name, WeakKeyDictionary())
    if loop not in per_loop:
        per_loop[loop] = asyncio.Semaphore(size)
    return per_loop[loop]


class Busy(Exception):
    """All conversion slots are taken and the queue is full."""


_in_flight: WeakKeyDictionary = WeakKeyDictionary()  # loop -> running + waiting


@asynccontextmanager
async def convert_slot() -> AsyncIterator[None]:
    """At most CONVERT_CONCURRENCY conversions at once and CONVERT_QUEUE waiting.
    Taken before the request body is read: a waiting request uses neither memory nor disk."""
    loop = asyncio.get_running_loop()
    if _in_flight.get(loop, 0) >= settings.CONVERT_CONCURRENCY + settings.CONVERT_QUEUE:
        raise Busy
    _in_flight[loop] = _in_flight.get(loop, 0) + 1
    try:
        async with shared_semaphore("convert", settings.CONVERT_CONCURRENCY):
            yield
    finally:
        _in_flight[loop] -= 1
