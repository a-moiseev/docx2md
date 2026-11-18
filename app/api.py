import tempfile
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, UploadFile

from app import settings
from app.options import ConvertResponse
from app.llm import ProviderNotConfigured, get_describer
from app.llm.base import UnknownProvider
from app.pipeline import PROMPT_VERSION, convert_docx, describe_markdown
from app.steps.pandoc import PandocError, PandocTimeout

app = FastAPI(title="docx2md", version="0.1.0")

ZIP_MAGIC = b"PK\x03\x04"  # docx — это zip-архив


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/convert", response_model=ConvertResponse)
async def convert(
    file: UploadFile,
    describe_images: bool = Form(True),
    provider: str = Form("anthropic"),
    model: str | None = Form(None),
) -> ConvertResponse:
    describer = None
    if describe_images:
        try:
            describer = get_describer(provider)
        except ProviderNotConfigured as e:
            code = 400 if isinstance(e, UnknownProvider) else 503
            raise HTTPException(code, f"{e}. Без описания картинок: describe_images=false")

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

        if describer is None:
            return ConvertResponse(markdown=markdown, warnings=warnings)
        markdown, images, usage, img_warnings = await describe_markdown(
            markdown, workdir, describer, model or describer.default_model
        )

    return ConvertResponse(
        markdown=markdown,
        warnings=warnings + img_warnings,
        images=images,
        usage=usage,
        prompt_version=PROMPT_VERSION,
    )
