"""docx → GitHub Flavored Markdown через pandoc."""

import asyncio
from asyncio.subprocess import PIPE
from pathlib import Path

FILTERS = Path(__file__).parent.parent / "filters"

PANDOC_ARGS = [
    "--from=docx",
    "--to=gfm",
    "--track-changes=all",  # правки и комментарии рецензентов
    "--wrap=none",  # не переносить строки, агенту не нужно
    "--extract-media=.",  # картинки в ./media относительно cwd
    f"--lua-filter={FILTERS / 'comments.lua'}",
]


class PandocError(Exception):
    pass


class PandocTimeout(PandocError):
    pass


async def docx_to_markdown(src: Path, workdir: Path, timeout: float) -> tuple[str, list[str]]:
    """Возвращает markdown и предупреждения pandoc. Картинки складываются в workdir/media."""
    proc = await asyncio.create_subprocess_exec(
        "pandoc", *PANDOC_ARGS, str(src), cwd=workdir, stdout=PIPE, stderr=PIPE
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
