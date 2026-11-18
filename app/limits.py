"""Ограничения для недоверенного входа и общие лимиты параллельности."""

import asyncio
import io
import zipfile
from pathlib import Path
from weakref import WeakKeyDictionary

from app import settings

MB = 1024 * 1024


class UnsafeDocument(Exception):
    """Документ отклонён до обработки (похоже на zip-бомбу или слишком велик)."""


def check_zip(source: Path | bytes) -> None:
    """Проверка по заголовкам архива, до распаковки. zipfile не отдаёт больше file_size
    из заголовка, поэтому проверки заголовков достаточно."""
    f = io.BytesIO(source) if isinstance(source, bytes) else source
    infos = zipfile.ZipFile(f).infolist()  # битый архив -> BadZipFile, это не «опасный», а 422
    if len(infos) > settings.MAX_ZIP_ENTRIES:
        raise UnsafeDocument(f"слишком много файлов в архиве: {len(infos)}")
    total = 0
    for i in infos:
        total += i.file_size
        if i.file_size > settings.MAX_ZIP_ENTRY_MB * MB:
            raise UnsafeDocument(f"слишком большой элемент архива: {i.filename}")
        if i.file_size > MB and i.file_size > settings.MAX_ZIP_RATIO * max(i.compress_size, 1):
            raise UnsafeDocument(f"подозрительно сильное сжатие: {i.filename}")
    if total > settings.MAX_UNZIPPED_MB * MB:
        raise UnsafeDocument(f"после распаковки больше {settings.MAX_UNZIPPED_MB} МБ")


_semaphores: dict[str, WeakKeyDictionary] = {}


def shared_semaphore(name: str, size: int) -> asyncio.Semaphore:
    """Семафор на весь процесс (по одному на event loop — у тестов их несколько)."""
    loop = asyncio.get_running_loop()
    per_loop = _semaphores.setdefault(name, WeakKeyDictionary())
    if loop not in per_loop:
        per_loop[loop] = asyncio.Semaphore(size)
    return per_loop[loop]
