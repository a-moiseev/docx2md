"""Images in the final markdown: finding them and building context for descriptions.

Works on the finished md (after pandoc and all steps), not on the docx: this way the context
already has comments and highlights, and images of embedded documents are found by the same code.
"""

import re
from dataclasses import dataclass, field

# pandoc writes images with sizes as <img src=... />, without sizes as ![alt](src)
IMG_RE = re.compile(
    r'<img\s[^>]*?src="(?P<src>[^"]+)"[^>]*?/?>|!\[(?P<alt>[^\]]*)\]\((?P<msrc>[^)\s]+)[^)]*\)'
)
ALT_RE = re.compile(r'\balt="([^"]*)"')
# line prefix: quotes and list indentation
PREFIX_RE = re.compile(r"^(?:[ \t]*>)*[ \t]*")
HEADING_RE = re.compile(r"^#{1,6}\s+(.+)")
CAPTION_RE = re.compile(r"^(рис\.|рисунок|иллюстрация|figure|fig\.)\s*\d*", re.IGNORECASE)
# Word's automatic alt text is noise, not a caption
AUTO_ALT_RE = re.compile(
    r"^(изображение выглядит как|рисунок, содержащий|a picture containing|picture)", re.IGNORECASE
)
TAG_RE = re.compile(r"<[^>]+>")

MAX_PARA = 500  # characters per context paragraph
BEFORE, AFTER = 2, 1  # paragraphs to take before and after


@dataclass
class ImageContext:
    heading: str = ""
    before: list[str] = field(default_factory=list)
    after: list[str] = field(default_factory=list)
    caption: str = ""

    def as_prompt(self) -> str:
        parts = []
        if self.heading:
            parts.append(f"Section: {self.heading}")
        if self.caption:
            parts.append(f"Caption: {self.caption}")
        if self.before:
            parts.append("Text before the image:\n" + "\n".join(self.before))
        if self.after:
            parts.append("Text after the image:\n" + "\n".join(self.after))
        return "\n\n".join(parts) or "No context."


@dataclass
class ImageRef:
    index: int  # figure number, in order of first appearance
    src: str  # path as in the md, relative to the request workdir
    lines: list[int]  # md lines with the image (the same image may appear twice)
    context: ImageContext


def _text(line: str) -> str:
    """The line without prefixes, html and images, with whitespace collapsed."""
    line = PREFIX_RE.sub("", line)
    line = IMG_RE.sub("", line)
    line = TAG_RE.sub(" ", line)
    line = re.sub(r"\s+", " ", line).strip(" |*_\\")
    return "" if re.fullmatch(r"[-:| ]*", line) else line  # table separator


def _context(lines: list[str], i: int, alt: str) -> ImageContext:
    ctx = ImageContext()
    for line in reversed(lines[:i]):
        m = HEADING_RE.match(PREFIX_RE.sub("", line))
        if m:
            ctx.heading = _text(m.group(1))[:MAX_PARA]
            break

    same = _text(lines[i])  # text on the same line as the image
    before = [same] if same else []
    for line in reversed(lines[:i]):
        if len(before) > BEFORE or HEADING_RE.match(PREFIX_RE.sub("", line)):
            break
        if IMG_RE.search(line):
            break  # a previous image: the text above belongs to it
        if t := _text(line):
            before.insert(0, t[:MAX_PARA])
    ctx.before = before[-BEFORE - (1 if same else 0) :]

    for line in lines[i + 1 :]:
        if len(ctx.after) >= AFTER or HEADING_RE.match(PREFIX_RE.sub("", line)):
            break
        if IMG_RE.search(line):
            break  # the next image: its text is not about this one
        if t := _text(line):
            if CAPTION_RE.match(t) and not ctx.caption:
                ctx.caption = t[:MAX_PARA]
                continue
            ctx.after.append(t[:MAX_PARA])

    if alt and not AUTO_ALT_RE.match(alt) and not ctx.caption:
        ctx.caption = alt[:MAX_PARA]
    return ctx


def find_images(markdown: str) -> list[ImageRef]:
    lines = markdown.split("\n")
    by_src: dict[str, ImageRef] = {}
    for i, line in enumerate(lines):
        for m in IMG_RE.finditer(line):
            src = m.group("src") or m.group("msrc")
            if src in by_src:
                by_src[src].lines.append(i)
                continue
            alt = m.group("alt") or ""
            if m.group("src") and (a := ALT_RE.search(m.group(0))):
                alt = a.group(1)
            by_src[src] = ImageRef(len(by_src) + 1, src, [i], _context(lines, i, alt.strip()))
    return list(by_src.values())
