"""Описание картинок: подготовка (формат, размер), отсев, дубли, параллельные вызовы LLM."""

import asyncio
import hashlib
import io
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app import settings
from app.llm.base import DescribeError, Describer
from app.steps.images import ImageRef

# форматы, которые принимают и Anthropic, и OpenAI
NATIVE = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif", "WEBP": "image/webp"}


class Skip(Exception):
    """Картинку не описываем; текст — причина для warnings."""


@dataclass
class Prepared:
    data: bytes
    media_type: str
    sha256: str


@dataclass
class ImageResult:
    ref: ImageRef
    description: str | None = None
    skipped: str | None = None  # причина, если не описана
    duplicate_of: int | None = None  # номер рисунка с тем же содержимым


@dataclass
class Usage:
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    described: int = 0
    failed: int = 0


def resolve(src: str, workdir: Path) -> Path:
    if "://" in src or src.startswith("data:"):
        raise Skip("внешняя ссылка, картинки нет в документе")
    path = (workdir / src).resolve()
    if not path.is_relative_to(workdir.resolve()) or not path.is_file():
        raise Skip("файл картинки не найден")
    return path


def prepare(raw: bytes) -> Prepared:
    sha = hashlib.sha256(raw).hexdigest()
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (UnidentifiedImageError, OSError):
        raise Skip("формат не поддерживается (EMF/WMF или битый файл)")

    w, h = img.size
    if max(w, h) < settings.IMAGE_MIN_SIDE:
        raise Skip(f"слишком маленькая ({w}×{h}), похоже на иконку")

    fmt = img.format
    animated = getattr(img, "is_animated", False)
    too_big = max(w, h) > settings.IMAGE_MAX_SIDE
    if fmt in NATIVE and not too_big and not animated:
        return Prepared(raw, NATIVE[fmt], sha)

    if too_big:
        img.thumbnail((settings.IMAGE_MAX_SIDE, settings.IMAGE_MAX_SIDE), Image.Resampling.LANCZOS)
    out_fmt = "JPEG" if fmt == "JPEG" else "PNG"  # анимацию, BMP, TIFF и т. п. — в PNG
    if out_fmt == "PNG" and img.mode not in ("RGB", "RGBA", "L", "LA", "P"):
        img = img.convert("RGBA")
    buf = io.BytesIO()
    img.save(buf, out_fmt, **({"quality": 90} if out_fmt == "JPEG" else {}))
    return Prepared(buf.getvalue(), NATIVE[out_fmt], sha)


async def describe_images(
    refs: list[ImageRef],
    workdir: Path,
    describer: Describer,
    model: str,
    prompt: str,
    concurrency: int | None = None,
) -> tuple[list[ImageResult], Usage]:
    usage = Usage(describer.provider, model)
    results = [ImageResult(r) for r in refs]
    first_by_sha: dict[str, ImageResult] = {}
    jobs: list[tuple[ImageResult, Prepared]] = []

    for res in results:
        try:
            prep = prepare(resolve(res.ref.src, workdir).read_bytes())
        except Skip as e:
            res.skipped = str(e)
            continue
        if prep.sha256 in first_by_sha:
            res.duplicate_of = first_by_sha[prep.sha256].ref.index
            continue
        first_by_sha[prep.sha256] = res
        jobs.append((res, prep))

    sem = asyncio.Semaphore(concurrency or settings.LLM_CONCURRENCY)

    async def run(res: ImageResult, prep: Prepared) -> None:
        async with sem:
            try:
                d = await describer.describe(
                    prep.data, prep.media_type, prompt, res.ref.context.as_prompt(), model
                )
            except DescribeError as e:
                res.skipped = str(e)
                usage.failed += 1
                return
        res.description = d.text
        usage.model = d.model or model
        usage.input_tokens += d.input_tokens
        usage.output_tokens += d.output_tokens
        usage.described += 1

    await asyncio.gather(*(run(r, p) for r, p in jobs))
    return results, usage
