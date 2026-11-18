"""Промпты лежат файлами <имя>.v<N>.md. Версия входит в ответ API, чтобы результаты
экспериментов можно было сравнивать; новая формулировка — новый файл, старый не меняем."""

from functools import cache
from pathlib import Path

DIR = Path(__file__).parent
DESCRIBE_IMAGE = "describe_image"
DESCRIBE_IMAGE_VERSION = "v1"


@cache
def load_prompt(name: str = DESCRIBE_IMAGE, version: str = DESCRIBE_IMAGE_VERSION) -> str:
    return (DIR / f"{name}.{version}.md").read_text(encoding="utf-8").strip()
