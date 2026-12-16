"""Prompts: versions live in the DB (edited in the admin panel), the initial v1 is <name>.v1.md.

The version is part of the API response and the journal, so experiment results can be compared.
A version's text never changes: new wording means a new version. The main one is is_default.
"""

import logging
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from sqlalchemy import func, select, update

DIR = Path(__file__).parent
DESCRIBE_IMAGE = "describe_image"
DESCRIBE_IMAGE_VERSION = "v1"  # the file version: initial and fallback

log = logging.getLogger("docx2md")


@dataclass(frozen=True)
class ActivePrompt:
    label: str  # describe_image.v2, for the response and the journal
    text: str


@cache
def load_prompt(name: str = DESCRIBE_IMAGE, version: str = DESCRIBE_IMAGE_VERSION) -> str:
    return (DIR / f"{name}.{version}.md").read_text(encoding="utf-8").strip()


def seed() -> None:
    """Empty table: insert the file v1 and make it the main one (after migrations at startup)."""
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
                comment="initial version from the file",
                is_default=True,
                created_by="system",
            )
        )
        s.commit()


def active_prompt(name: str = DESCRIBE_IMAGE) -> ActivePrompt:
    """Main version from the DB; if the DB is unavailable or empty, the file v1 (keeps working)."""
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
        log.exception("prompt: failed to read from the DB, using the file version")
    return ActivePrompt(f"{name}.{DESCRIBE_IMAGE_VERSION}", load_prompt(name))


def create_version(text: str, comment: str | None, by: str | None, name: str = DESCRIBE_IMAGE):
    """New version = latest + 1. It does not become the main one: that is a separate action."""
    from app import db
    from app.models import Prompt

    text = text.replace("\r\n", "\n").strip()
    if len(text) < 20:
        raise ValueError("Prompt text is too short")
    with db.session() as s:
        latest = s.scalars(
            select(Prompt).where(Prompt.name == name).order_by(Prompt.version.desc())
        ).first()
        if latest is not None and latest.text == text:
            raise ValueError(f"Text is the same as {latest.label}: no new version needed")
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
            raise ValueError("No such version")
        s.execute(update(Prompt).where(Prompt.name == p.name).values(is_default=False))
        p.is_default = True
        s.commit()
