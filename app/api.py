import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile

from app import settings
from app.options import ConvertResponse
from app.pipeline import convert_docx
from app.steps.pandoc import PandocError, PandocTimeout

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
        try:
            markdown, warnings = await convert_docx(raw, workdir)
        except PandocTimeout as e:
            raise HTTPException(504, str(e))
        except PandocError as e:
            raise HTTPException(422, f"Не удалось сконвертировать: {e}")
        except Exception as e:  # битый zip, нет word/document.xml и т. п.
            raise HTTPException(422, f"Не удалось прочитать docx: {e}")

    return ConvertResponse(markdown=markdown, warnings=warnings)
