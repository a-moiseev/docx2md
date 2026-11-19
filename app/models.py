from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class Conversion(Base):
    """Журнал запросов к /v1/convert. Только метаданные — текста ТЗ здесь нет (NDA)."""

    __tablename__ = "conversion"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    request_id: Mapped[str] = mapped_column(String(64), index=True)
    client: Mapped[str | None] = mapped_column(String(64), index=True)
    file: Mapped[str | None] = mapped_column(String(255))
    size_kb: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[int] = mapped_column(Integer, index=True)
    error: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(Integer)
    convert_ms: Mapped[int | None] = mapped_column(Integer)
    describe_ms: Mapped[int | None] = mapped_column(Integer)
    describe_images: Mapped[bool | None] = mapped_column(Boolean)
    provider: Mapped[str | None] = mapped_column(String(32), index=True)
    model: Mapped[str | None] = mapped_column(String(64), index=True)
    prompt_version: Mapped[str | None] = mapped_column(String(64))
    images: Mapped[int | None] = mapped_column(Integer)
    described: Mapped[int | None] = mapped_column(Integer)
    failed: Mapped[int | None] = mapped_column(Integer)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    md_chars: Mapped[int | None] = mapped_column(Integer)
    warnings: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.client} {self.file}"


class ApiToken(Base):
    """Токен API, выданный в админке. Хранится только sha256 — сам токен показывается один раз."""

    __tablename__ = "api_token"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)  # клиент: n8n, analyst…
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    prefix: Mapped[str] = mapped_column(String(16))  # первые символы — узнать токен в списке
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_by: Mapped[str | None] = mapped_column(String(64))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def active(self) -> bool:
        return self.revoked_at is None

    def __str__(self) -> str:
        return self.name


class Prompt(Base):
    """Версия промпта. Текст не меняется после создания: новая формулировка — новая версия,
    иначе результаты экспериментов не сравнить по prompt_version."""

    __tablename__ = "prompt"
    __table_args__ = (UniqueConstraint("name", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64))  # describe_image
    version: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_by: Mapped[str | None] = mapped_column(String(64))

    @property
    def label(self) -> str:
        return f"{self.name}.v{self.version}"

    def __str__(self) -> str:
        return self.label
