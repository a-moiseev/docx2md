"""Request journal in the DB, for the admin panel. A DB error must not fail the conversion."""

import logging

from app import db
from app.models import Conversion

log = logging.getLogger("docx2md")


def save(request_id: str, status: int, duration_ms: int, fields: dict, warnings: list[str]) -> None:
    llm = fields.get("llm") or {}
    row = Conversion(
        request_id=request_id,
        client=fields.get("client"),
        file=(fields.get("file") or "")[:255] or None,
        size_kb=fields.get("size_kb"),
        status=status,
        error=fields.get("error"),
        duration_ms=duration_ms,
        convert_ms=fields.get("convert_ms"),
        describe_ms=fields.get("describe_ms"),
        describe_images=fields.get("describe_images"),
        provider=llm.get("provider"),
        model=llm.get("model"),
        prompt_version=fields.get("prompt_version"),
        images=fields.get("images"),
        described=llm.get("described"),
        failed=llm.get("failed"),
        input_tokens=llm.get("input_tokens"),
        output_tokens=llm.get("output_tokens"),
        md_chars=fields.get("md_chars"),
        warnings=warnings or None,
    )
    try:
        with db.session() as s:
            s.add(row)
            s.commit()
    except Exception:
        log.exception("journal: failed to write the request")
