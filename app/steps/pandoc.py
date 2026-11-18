"""docx → GitHub Flavored Markdown через pandoc."""

import asyncio
from asyncio.subprocess import PIPE
from pathlib import Path

from app import settings
from app.limits import shared_semaphore

FILTERS = Path(__file__).parent.parent / "filters"

PANDOC_ARGS = [
    "--sandbox",  # недоверенный вход: без сети и чтения посторонних файлов
    "--from=docx",
    "--to=gfm",
    "--track-changes=all",  # правки и комментарии рецензентов
    "--wrap=none",  # не переносить строки, агенту не нужно
    f"--lua-filter={FILTERS / 'comments.lua'}",
]


class PandocError(Exception):
    pass


class PandocTimeout(PandocError):
    pass


async def docx_to_markdown(
    src: Path, cwd: Path, timeout: float, media_dir: str = ".", shift_headings: int = 0
) -> tuple[str, list[str]]:
    """Возвращает markdown и предупреждения pandoc.

    Картинки складываются в cwd/media_dir/media, ссылки в md — относительно cwd.
    shift_headings сдвигает уровни заголовков (для вложенных документов).
    """
    args = [*PANDOC_ARGS, f"--extract-media={media_dir}"]
    if shift_headings:
        args.append(f"--shift-heading-level-by={shift_headings}")
    rts = ["+RTS", f"-M{settings.PANDOC_MAX_MEM}", "-RTS"]  # лимит памяти рантайма Haskell
    async with shared_semaphore("pandoc", settings.PANDOC_CONCURRENCY):
        proc = await asyncio.create_subprocess_exec(
            "pandoc", *rts, *args, str(src), cwd=cwd, stdout=PIPE, stderr=PIPE
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise PandocTimeout(f"pandoc не уложился в {timeout:.0f} с")

    stderr = err.decode(errors="replace").strip()
    if proc.returncode != 0:
        raise PandocError(stderr or f"pandoc завершился с кодом {proc.returncode}")
    warnings = [line for line in stderr.splitlines() if line.strip()]
    return out.decode(), warnings
