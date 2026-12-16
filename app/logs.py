"""Logs: ECS (Elastic Common Schema) JSON for Kibana, or readable text locally.

One record is one line on stdout. Own fields go under `docx2md.*` so they do not clash with ECS
(where client and file are objects). Extra fields are passed like this:
    log.info("...", extra={"ecs": {"http": {...}}, "fields": {"images": 3}})
Tokens, document content and image descriptions are never logged.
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
    """request_id is set when the record is created: it may be formatted outside the request."""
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
    """For local development: time, level, message and fields on one line."""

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
    """Root logger to stdout in the configured format; uvicorn logs go there too.

    Called on import of app.api: uvicorn configures logging earlier, and we override it.
    The uvicorn access log is off: each request gets our own summary record instead.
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
                # LLM SDKs log every HTTP request
                "httpx": {"level": "WARNING"},
                "httpx2": {"level": "WARNING"},
                "anthropic": {"level": "WARNING"},
                "openai": {"level": "WARNING"},
            },
        }
    )
