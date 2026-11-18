import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile

from app import settings
from app.options import ConvertResponse
from app.steps.highlight import mark_highlights, render_marks
from app.steps.pandoc import PandocError, PandocTimeout, docx_to_markdown

app = FastAPI(title="docx2md", version="0.1.0")

ZIP_MAGIC = b"PK\x03\x04"  # docx — это zip-архив


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/convert", response_model=ConvertResponse)
async def convert(file: UploadFile) -> ConvertResponse:
    if not (file.filename or "").lower().endswith(".docx"):
        raise HTTPException(415, "Нужен файл .docx")

    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Файл больше {settings.MAX_UPLOAD_MB} МБ")
    if not data.startswith(ZIP_MAGIC):
        raise HTTPException(415, "Файл не похож на .docx")

    with tempfile.TemporaryDirectory(prefix="docx2md-") as tmp:
        workdir = Path(tmp)
        raw = workdir / "raw.docx"
        raw.write_bytes(data)
        src = workdir / "input.docx"
        try:
            mark_highlights(raw, src)
        except Exception as e:
            raise HTTPException(422, f"Не удалось прочитать docx: {e}")
        try:
            markdown, warnings = await docx_to_markdown(src, workdir, settings.PANDOC_TIMEOUT)
        except PandocTimeout as e:
            raise HTTPException(504, str(e))
        except PandocError as e:
            raise HTTPException(422, f"Не удалось сконвертировать: {e}")

    return ConvertResponse(markdown=render_marks(markdown), warnings=warnings)
