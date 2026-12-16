"""Image descriptions: preparation (format, size), filtering, duplicates, parallel LLM calls."""

import asyncio
import hashlib
import io
import re
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app import settings
from app.limits import shared_semaphore
from app.llm.base import DescribeError, Describer
from app.steps.images import PREFIX_RE, ImageRef

# formats accepted by both Anthropic and OpenAI
NATIVE = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif", "WEBP": "image/webp"}


class Skip(Exception):
    """The image is not described; the text is the reason, for warnings."""


@dataclass
class Prepared:
    data: bytes
    media_type: str
    sha256: str


@dataclass
class ImageResult:
    ref: ImageRef
    description: str | None = None
    skipped: str | None = None  # reason, if not described
    duplicate_of: int | None = None  # number of the figure with the same content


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
        img: Image.Image = Image.open(io.BytesIO(raw))  # reads the header only
        w, h = img.size
        if w * h > settings.IMAGE_MAX_PIXELS:
            raise Skip(f"слишком большая по пикселям ({w}×{h}), не открываем")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img.load()
    except (UnidentifiedImageError, OSError):
        raise Skip("формат не поддерживается (EMF/WMF или битый файл)")
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise Skip("слишком большая по пикселям, не открываем")

    if max(w, h) < settings.IMAGE_MIN_SIDE:
        raise Skip(f"слишком маленькая ({w}×{h}), похоже на иконку")

    fmt = img.format
    animated = getattr(img, "is_animated", False)
    too_big = max(w, h) > settings.IMAGE_MAX_SIDE
    if fmt in NATIVE and not too_big and not animated:
        return Prepared(raw, NATIVE[fmt], sha)

    if too_big:
        img.thumbnail((settings.IMAGE_MAX_SIDE, settings.IMAGE_MAX_SIDE), Image.Resampling.LANCZOS)
    out_fmt = "JPEG" if fmt == "JPEG" else "PNG"  # animations, BMP, TIFF, etc. become PNG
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
        if len(jobs) >= settings.MAX_IMAGES:
            res.skipped = f"не описана: больше {settings.MAX_IMAGES} картинок в документе"
            continue
        jobs.append((res, prep))

    sem = asyncio.Semaphore(concurrency or settings.LLM_CONCURRENCY)
    global_sem = shared_semaphore("llm", settings.LLM_GLOBAL_CONCURRENCY)

    async def run(res: ImageResult, prep: Prepared) -> None:
        async with sem, global_sem:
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


LIST_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
APPENDIX = "## 🖼 Описания рисунков из таблиц"


def _marker(res: ImageResult, first: bool) -> str:
    n = res.ref.index
    if res.duplicate_of:
        return f"[🖼 Рисунок {n} — то же, что Рисунок {res.duplicate_of}]"
    if res.skipped:
        return f"[🖼 Рисунок {n}: не описан — {res.skipped}]"
    return f"[🖼 Рисунок {n}]" if first else f"[🖼 Рисунок {n} — описание выше]"


def _const(text: str) -> Callable[[re.Match[str]], str]:
    """A literal re.sub replacement, without expanding \\1 and \\g<...>."""
    return lambda _: text


def _block(res: ImageResult, prefix: str) -> list[str]:
    q = prefix + "> "
    lines = [f"{q}**🖼 Рисунок {res.ref.index}**", q.rstrip()]
    lines += [(q + line).rstrip() for line in (res.description or "").strip().split("\n")]
    return lines


def render_descriptions(markdown: str, results: list[ImageResult]) -> str:
    """Image tags -> [🖼 Рисунок N] markers; descriptions go as a quote right below the line
    with the image, or to a section at the end for images in tables and HTML."""
    lines = markdown.split("\n")
    after: dict[int, list[str]] = {}  # line number -> blocks to insert after it
    appendix: list[str] = []

    for res in results:
        tag_re = re.compile(
            r'<img\s[^>]*?src="' + re.escape(res.ref.src) + r'"[^>]*?/?>'
            r"|!\[[^\]]*\]\(" + re.escape(res.ref.src) + r"[^)]*\)"
        )
        for k, i in enumerate(res.ref.lines):
            first = k == 0
            lines[i] = tag_re.sub(_const(_marker(res, first)), lines[i])
            if not (first and res.description):
                continue
            m = PREFIX_RE.match(lines[i])  # always matches, at least the empty string
            prefix = m.group(0) if m else ""
            body = lines[i][len(prefix) :]
            if body.startswith(("|", "<")):  # a table or an HTML block
                appendix += ["", *_block(res, "")]
                continue
            if m := LIST_RE.match(body):  # continuation of a list item: indented
                prefix += " " * len(m.group(0))
            after.setdefault(i, []).extend([prefix.rstrip(), *_block(res, prefix), prefix.rstrip()])

    out = []
    for i, line in enumerate(lines):
        out.append(line)
        block = after.get(i, [])
        if block and i + 1 < len(lines) and lines[i + 1].strip() == block[-1].strip():
            block = block[:-1]  # the next line is already blank: avoid a double gap
        out.extend(block)
    md = "\n".join(out)
    if appendix:
        md = md.rstrip("\n") + f"\n\n---\n\n{APPENDIX}\n" + "\n".join(appendix) + "\n"
    return md
