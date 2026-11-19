"""Промпты: версии в БД (правятся в админке), исходная v1 — файлом <имя>.v1.md.

Версия входит в ответ API и журнал, чтобы результаты экспериментов можно было сравнивать.
Текст версии не меняется: новая формулировка — новая версия. Основная версия — is_default.
"""

import logging
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from sqlalchemy import func, select, update

DIR = Path(__file__).parent
DESCRIBE_IMAGE = "describe_image"
DESCRIBE_IMAGE_VERSION = "v1"  # файловая версия — исходная и запасная

log = logging.getLogger("docx2md")


@dataclass(frozen=True)
class ActivePrompt:
    label: str  # describe_image.v2 — в ответ и журнал
    text: str


@cache
def load_prompt(name: str = DESCRIBE_IMAGE, version: str = DESCRIBE_IMAGE_VERSION) -> str:
    return (DIR / f"{name}.{version}.md").read_text(encoding="utf-8").strip()


def seed() -> None:
    """Пустая таблица — кладём файловую v1 и делаем её основной (после миграций при старте)."""
    from app import db
    from app.models import Prompt

    with db.session() as s:
        if s.scalar(select(func.count()).select_from(Prompt).where(Prompt.name == DESCRIBE_IMAGE)):
            return
        s.add(
            Prompt(
                name=DESCRIBE_IMAGE,
                version=int(DESCRIBE_IMAGE_VERSION[1:]),
                text=load_prompt(),
                comment="исходная версия из файла",
                is_default=True,
                created_by="system",
            )
        )
        s.commit()


def active_prompt(name: str = DESCRIBE_IMAGE) -> ActivePrompt:
    """Основная версия из БД; БД недоступна или пуста — файловая v1 (описания не ломаем)."""
    from app import db
    from app.models import Prompt

    try:
        with db.session() as s:
            p = s.scalars(
                select(Prompt)
                .where(Prompt.name == name, Prompt.is_default.is_(True))
                .order_by(Prompt.version.desc())
            ).first()
        if p is not None:
            return ActivePrompt(p.label, p.text)
    except Exception:
        log.exception("промпт: не удалось прочитать из БД, беру файловую версию")
    return ActivePrompt(f"{name}.{DESCRIBE_IMAGE_VERSION}", load_prompt(name))


def create_version(text: str, comment: str | None, by: str | None, name: str = DESCRIBE_IMAGE):
    """Новая версия = последняя + 1. Основной не становится — это отдельное действие."""
    from app import db
    from app.models import Prompt

    text = text.replace("\r\n", "\n").strip()
    if len(text) < 20:
        raise ValueError("Текст промпта слишком короткий")
    with db.session() as s:
        latest = s.scalars(
            select(Prompt).where(Prompt.name == name).order_by(Prompt.version.desc())
        ).first()
        if latest is not None and latest.text == text:
            raise ValueError(f"Текст совпадает с {latest.label} — новая версия не нужна")
        p = Prompt(
            name=name,
            version=(latest.version if latest else 0) + 1,
            text=text,
            comment=comment or None,
            created_by=by,
        )
        s.add(p)
        s.commit()
        return p


def make_default(prompt_id: int) -> None:
    from app import db
    from app.models import Prompt

    with db.session() as s:
        p = s.get(Prompt, prompt_id)
        if p is None:
            raise ValueError("Нет такой версии")
        s.execute(update(Prompt).where(Prompt.name == p.name).values(is_default=False))
        p.is_default = True
        s.commit()
