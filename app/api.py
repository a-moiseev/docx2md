import asyncio
import logging
import re
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse

from app import journal, settings
from app.admin import PREFIX as ADMIN
from app.admin import setup_admin
from app.auth import require_token
from app.limits import Busy, UnsafeDocument, convert_slot
from app.llm import ProviderNotConfigured, get_describer
from app.llm.base import UnknownProvider
from app.logs import request_id, setup_logging
from app.options import ConvertResponse
from app.pipeline import convert_docx, describe_markdown
from app.prompts import active_prompt
from app.steps.pandoc import PandocError, PandocTimeout

setup_logging()
log = logging.getLogger("docx2md")

docs: dict[str, Any] = (
    {} if settings.ENABLE_DOCS else {"docs_url": None, "redoc_url": None, "openapi_url": None}
)
app = FastAPI(title="docx2md", version="0.1.0", **docs)
setup_admin(app)  # /admin has its own login and password, no Bearer token

ZIP_MAGIC = b"PK\x03\x04"  # a docx is a zip archive
PUBLIC = {"/health"} | ({"/docs", "/redoc", "/openapi.json"} if settings.ENABLE_DOCS else set())
JOURNAL = {"/v1/convert"}  # logged to the DB journal (only requests with a valid token)
QUIET = {"/health"}  # Kubernetes probes every few seconds: successful ones are not logged
REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")


@app.middleware("http")
async def access(request: Request, call_next):
    """request_id → token (before reading the body) → handler → one summary log record."""
    rid = request.headers.get("x-request-id", "")
    rid = rid if REQUEST_ID_RE.fullmatch(rid) else uuid.uuid4().hex
    token = request_id.set(rid)
    request.state.fields = {}  # fields of the summary record, filled by the handler
    request.state.warnings = []  # conversion warnings, for the DB journal only
    started = time.perf_counter()
    status = 500
    try:
        path = request.url.path
        if path not in PUBLIC and not _is_admin(path):  # closed unless explicitly public
            try:
                # DB access in a thread so the event loop is not blocked
                request.state.fields["client"] = await asyncio.to_thread(require_token, request)
            except HTTPException as e:
                response = _error(request, e)
                status = response.status_code
                response.headers["X-Request-ID"] = rid
                return response
        if path not in JOURNAL:
            response = await call_next(request)
        elif error := _check_length(request):
            response = _error(request, error)
        else:
            try:
                async with convert_slot():
                    response = await call_next(request)
            except Busy:
                busy = HTTPException(503, "Service is busy, retry later", {"Retry-After": "10"})
                response = _error(request, busy)
        status = response.status_code
        response.headers["X-Request-ID"] = rid
        return response
    finally:
        seconds = time.perf_counter() - started
        quiet = request.url.path in QUIET or request.url.path.startswith(f"{ADMIN}/statics/")
        if not (quiet and status < 400):
            _log_request(request, status, seconds)
        fields = request.state.fields
        if request.url.path in JOURNAL and fields.get("client"):
            await asyncio.to_thread(
                journal.save, rid, status, round(seconds * 1000), fields, request.state.warnings
            )
        request_id.reset(token)


def _error(request: Request, e: HTTPException) -> JSONResponse:
    request.state.fields["error"] = e.detail
    return JSONResponse({"detail": e.detail}, e.status_code, headers=e.headers)


def _check_length(request: Request) -> HTTPException | None:
    """Size from Content-Length, before reading the body: a large request never reaches memory
    or disk. Without Content-Length (chunked) the size is unknown, so such requests are refused."""
    if request.method != "POST":
        return None
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        return HTTPException(411, "Content-Length header required")
    limit = (settings.MAX_UPLOAD_MB + 1) * 1024 * 1024  # +1 MB for multipart and form fields
    if int(length) > limit:
        return HTTPException(413, f"File is larger than {settings.MAX_UPLOAD_MB} MB")
    return None


def _is_admin(path: str) -> bool:
    return path == ADMIN or path.startswith(f"{ADMIN}/")


def _log_request(request: Request, status: int, seconds: float) -> None:
    level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
    log.log(
        level,
        f"{request.method} {request.url.path} {status} {seconds * 1000:.0f} ms",
        extra={
            "ecs": {
                "http": {
                    "request": {"method": request.method},
                    "response": {"status_code": status},
                },
                "url": {"path": request.url.path},
                "client": {"ip": request.client.host if request.client else None},
                "event": {"duration": int(seconds * 1e9)},  # ECS: nanoseconds
            },
            "fields": request.state.fields,
        },
    )


@app.exception_handler(HTTPException)
async def remember_error(request: Request, exc: HTTPException):
    """Error text goes to the summary log record; the response is unchanged."""
    fields = getattr(request.state, "fields", None)
    if fields is not None:
        fields.setdefault("error", exc.detail)
    return await http_exception_handler(request, exc)


async def _save_upload(file: UploadFile, dest: Path, fields: dict) -> None:
    """Copies the upload to disk in chunks, never holding the whole file in memory."""
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    chunk_size = settings.UPLOAD_CHUNK_KB * 1024
    size = 0
    with dest.open("wb") as out:
        while chunk := await file.read(chunk_size):
            if size == 0 and not chunk.startswith(ZIP_MAGIC):
                raise HTTPException(415, "File does not look like a .docx")
            size += len(chunk)
            fields["size_kb"] = size // 1024
            if size > limit:
                raise HTTPException(413, f"File is larger than {settings.MAX_UPLOAD_MB} MB")
            out.write(chunk)
    if size == 0:
        raise HTTPException(415, "File does not look like a .docx")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/convert", response_model=ConvertResponse)
async def convert(
    request: Request,
    file: UploadFile,
    describe_images: bool = Form(True),
    provider: str = Form("anthropic"),
    model: str | None = Form(None),
) -> ConvertResponse:
    fields = request.state.fields
    fields.update(file=file.filename, describe_images=describe_images)
    describer = None
    if describe_images:
        try:
            describer = get_describer(provider)
        except ProviderNotConfigured as e:
            code = 400 if isinstance(e, UnknownProvider) else 503
            raise HTTPException(code, f"{e}. To skip image descriptions: describe_images=false")

    if not (file.filename or "").lower().endswith(".docx"):
        raise HTTPException(415, "A .docx file is required")

    with tempfile.TemporaryDirectory(prefix="docx2md-") as tmp:
        workdir = Path(tmp)
        raw = workdir / "raw.docx"
        await _save_upload(file, raw, fields)
        t = time.perf_counter()
        try:
            markdown, warnings = await convert_docx(raw, workdir)
        except UnsafeDocument as e:
            raise HTTPException(413, f"Document rejected: {e}")
        except PandocTimeout as e:
            raise HTTPException(504, str(e))
        except PandocError as e:
            log.warning("pandoc: %s", e)
            raise HTTPException(422, "Failed to convert the document (pandoc error)")
        except Exception:  # broken zip, no word/document.xml, etc.
            log.exception("docx could not be read")
            raise HTTPException(
                422, "Failed to read the docx: the file is corrupted or not a Word document"
            )
        finally:
            fields["convert_ms"] = round((time.perf_counter() - t) * 1000)

        if describer is None:
            request.state.warnings.extend(warnings)
            fields.update(warnings=len(warnings), md_chars=len(markdown))
            return ConvertResponse(markdown=markdown, warnings=warnings)
        t = time.perf_counter()
        prompt = await asyncio.to_thread(active_prompt)
        markdown, images, usage, img_warnings = await describe_markdown(
            markdown, workdir, describer, model or describer.default_model, prompt
        )
        fields["describe_ms"] = round((time.perf_counter() - t) * 1000)

    request.state.warnings.extend(warnings + img_warnings)
    fields.update(
        warnings=len(warnings) + len(img_warnings),
        md_chars=len(markdown),
        images=len(images),
        llm=usage.model_dump(),
        prompt_version=prompt.label,
    )
    return ConvertResponse(
        markdown=markdown,
        warnings=warnings + img_warnings,
        images=images,
        usage=usage,
        prompt_version=prompt.label,
    )
