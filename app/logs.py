"""Логи: JSON по ECS (Elastic Common Schema) для Kibana или читаемый текст локально.

Одна запись — одна строка в stdout. Свои поля — в `docx2md.*`, чтобы не конфликтовать с ECS
(client, file там — объекты). Дополнительные поля передаются так:
    log.info("...", extra={"ecs": {"http": {...}}, "fields": {"images": 3}})
Токены, содержимое документов и тексты описаний в лог не пишем.
"""

import contextvars
import json
import logging
import logging.config
from datetime import UTC, datetime
from typing import Any

from app import settings

request_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)


_base_factory = logging.getLogRecordFactory()


def _record_factory(*args, **kwargs) -> logging.LogRecord:
    """request_id кладём в запись при создании: форматировать её могут уже вне запроса."""
    record = _base_factory(*args, **kwargs)
    record.request_id = request_id.get()
    return record


logging.setLogRecordFactory(_record_factory)


def _merge(dst: dict, src: dict) -> None:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst[k] = v


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        doc: dict[str, Any] = {
            "@timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "log": {"level": record.levelname.lower(), "logger": record.name},
            "message": record.getMessage(),
            "service": {"name": "docx2md"},
            "ecs": {"version": "8.11.0"},
        }
        rid = getattr(record, "request_id", None)
        if rid:
            doc["http"] = {"request": {"id": rid}}
        _merge(doc, getattr(record, "ecs", None) or {})
        fields = getattr(record, "fields", None)
        if fields:
            _merge(doc.setdefault("docx2md", {}), fields)
        if record.exc_info:
            exc_type, exc, _ = record.exc_info
            doc["error"] = {
                "type": exc_type.__name__ if exc_type else None,
                "message": str(exc),
                "stack_trace": self.formatException(record.exc_info),
            }
        return json.dumps(doc, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    """Для локальной разработки: время, уровень, сообщение, поля одной строкой."""

    def format(self, record: logging.LogRecord) -> str:
        line = f"{self.formatTime(record, '%H:%M:%S')} {record.levelname:<7} {record.getMessage()}"
        extra: dict[str, Any] = {}
        _merge(extra, getattr(record, "ecs", None) or {})
        _merge(extra, getattr(record, "fields", None) or {})
        if extra:
            line += " " + json.dumps(extra, ensure_ascii=False, default=str)
        rid = getattr(record, "request_id", None)
        if rid:
            line += f" [{rid}]"
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


def setup_logging() -> None:
    """Корневой логгер в stdout в нужном формате; логи uvicorn — туда же.

    Вызывается при импорте app.api: uvicorn настраивает логи раньше, мы их перекрываем.
    Access-лог uvicorn выключен — на каждый запрос пишем свою итоговую запись.
    """
    fmt = JsonFormatter if settings.LOG_FORMAT == "json" else TextFormatter
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"default": {"()": fmt}},
            "handlers": {
                "stdout": {
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stdout",
                    "formatter": "default",
                }
            },
            "root": {"level": settings.LOG_LEVEL, "handlers": ["stdout"]},
            "loggers": {
                "uvicorn": {"handlers": [], "propagate": True},
                "uvicorn.error": {"handlers": [], "propagate": True},
                "uvicorn.access": {"handlers": [], "propagate": False, "level": "WARNING"},
                # SDK LLM пишут каждый HTTP-запрос
                "httpx": {"level": "WARNING"},
                "httpx2": {"level": "WARNING"},
                "anthropic": {"level": "WARNING"},
                "openai": {"level": "WARNING"},
            },
        }
    )
