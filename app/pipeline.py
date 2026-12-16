"""docx → markdown pipeline: steps before pandoc, pandoc, steps after."""

from dataclasses import asdict
from pathlib import Path

from app import settings
from app.limits import check_zip
from app.llm.base import Describer
from app.options import ImageInfo, UsageInfo
from app.prompts import ActivePrompt
from app.steps.describe import describe_images, render_descriptions
from app.steps.embeddings import extract_embeddings, render_embeds
from app.steps.highlight import mark_highlights, render_marks
from app.steps.images import find_images
from app.steps.pandoc import docx_to_markdown
from app.steps.toc import strip_toc
from app.steps.xlsx import xlsx_to_markdown

MAX_EMBED_DEPTH = 2


async def convert_docx(
    raw: Path, root: Path, rel: str = ".", depth: int = 0
) -> tuple[str, list[str]]:
    """raw is the source docx; root is the request workdir; rel is this document's dir in root.

    Errors in the main document are raised, errors in embedded documents become warnings.
    """
    check_zip(raw)
    workdir = root / rel
    workdir.mkdir(parents=True, exist_ok=True)

    no_embeds = workdir / "no_embeds.docx"
    embeds = extract_embeddings(raw, no_embeds)
    no_toc = workdir / "no_toc.docx"
    strip_toc(no_embeds, no_toc)
    src = workdir / "input.docx"
    mark_highlights(no_toc, src)

    markdown, warnings = await docx_to_markdown(
        src, root, settings.PANDOC_TIMEOUT, media_dir=rel, shift_headings=2 * depth
    )
    markdown = render_marks(markdown)

    parts = []
    for e in embeds:
        content = None
        ext = Path(e.name).suffix.lower()
        try:
            if e.index > settings.MAX_EMBEDS:
                w = [f"not processed: more than {settings.MAX_EMBEDS} attachments in the document"]
            elif ext == ".docx" and depth < MAX_EMBED_DEPTH:
                sub = f"{rel}/embed{e.index}"
                (root / sub).mkdir(parents=True, exist_ok=True)
                (root / sub / "raw.docx").write_bytes(e.data)
                content, w = await convert_docx(root / sub / "raw.docx", root, sub, depth + 1)
            elif ext == ".xlsx":
                check_zip(e.data)
                content, w = xlsx_to_markdown(e.data)
            else:
                w = [f"format {ext or e.name} is not supported"]
        except Exception as exc:  # noqa: BLE001 — an embedded file must not fail the whole document
            w = [f"conversion failed: {exc}"]
        warnings += [f"attachment {e.index} ({e.name}): {x}" for x in w]
        parts.append((e, content))

    return render_embeds(markdown, parts), warnings


async def describe_markdown(
    markdown: str, root: Path, describer: Describer, model: str, prompt: ActivePrompt
) -> tuple[str, list[ImageInfo], UsageInfo, list[str]]:
    """Describes the images of the final md and inserts the descriptions. Images are in root."""
    refs = find_images(markdown)
    results, usage = await describe_images(refs, root, describer, model, prompt.text)
    images = [
        ImageInfo(
            index=r.ref.index,
            src=r.ref.src,
            description=r.description,
            skipped=r.skipped,
            duplicate_of=r.duplicate_of,
        )
        for r in results
    ]
    warnings = [f"figure {r.ref.index} ({r.ref.src}): {r.skipped}" for r in results if r.skipped]
    return render_descriptions(markdown, results), images, UsageInfo(**asdict(usage)), warnings
