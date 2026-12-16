"""docx → GitHub Flavored Markdown via pandoc."""

import asyncio
from asyncio.subprocess import PIPE
from pathlib import Path

from app import settings
from app.limits import shared_semaphore

FILTERS = Path(__file__).parent.parent / "filters"

PANDOC_ARGS = [
    "--sandbox",  # untrusted input: no network, no reading of other files
    "--from=docx",
    "--to=gfm",
    "--track-changes=all",  # tracked changes and reviewer comments
    "--wrap=none",  # no line wrapping, the agent does not need it
    f"--lua-filter={FILTERS / 'comments.lua'}",
    f"--lua-filter={FILTERS / 'cleanup.lua'}",  # no widths, alignment or image sizes
]


class PandocError(Exception):
    pass


class PandocTimeout(PandocError):
    pass


async def docx_to_markdown(
    src: Path, cwd: Path, timeout: float, media_dir: str = ".", shift_headings: int = 0
) -> tuple[str, list[str]]:
    """Returns markdown and pandoc warnings.

    Images are extracted to cwd/media_dir/media, md links are relative to cwd.
    shift_headings shifts heading levels (for embedded documents).
    """
    args = [*PANDOC_ARGS, f"--extract-media={media_dir}"]
    if shift_headings:
        args.append(f"--shift-heading-level-by={shift_headings}")
    rts = ["+RTS", f"-M{settings.PANDOC_MAX_MEM}", "-RTS"]  # Haskell runtime memory limit
    async with shared_semaphore("pandoc", settings.PANDOC_CONCURRENCY):
        proc = await asyncio.create_subprocess_exec(
            "pandoc", *rts, *args, str(src), cwd=cwd, stdout=PIPE, stderr=PIPE
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout)
        except TimeoutError:
            proc.kill()
            await proc.wait()
            raise PandocTimeout(f"pandoc timed out after {timeout:.0f} s")

    stderr = err.decode(errors="replace").strip()
    if proc.returncode != 0:
        raise PandocError(stderr or f"pandoc exited with code {proc.returncode}")
    warnings = [line for line in stderr.splitlines() if line.strip()]
    return out.decode(), warnings
