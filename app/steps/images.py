"""Картинки в итоговом markdown: поиск и контекст для описания.

Работаем по готовому md (после pandoc и всех шагов), а не по docx: так в контексте уже
есть комментарии и выделения, а картинки вложенных документов находятся тем же кодом.
"""

import re
from dataclasses import dataclass, field

# pandoc пишет картинки с размерами как <img src=... />, без размеров — как ![alt](src)
IMG_RE = re.compile(
    r'<img\s[^>]*?src="(?P<src>[^"]+)"[^>]*?/?>|!\[(?P<alt>[^\]]*)\]\((?P<msrc>[^)\s]+)[^)]*\)'
)
ALT_RE = re.compile(r'\balt="([^"]*)"')
# префикс строки: цитаты и отступы списков
PREFIX_RE = re.compile(r"^(?:[ \t]*>)*[ \t]*")
HEADING_RE = re.compile(r"^#{1,6}\s+(.+)")
CAPTION_RE = re.compile(r"^(рис\.|рисунок|иллюстрация|figure|fig\.)\s*\d*", re.IGNORECASE)
# автоматические alt от Word — шум, не подпись
AUTO_ALT_RE = re.compile(
    r"^(изображение выглядит как|рисунок, содержащий|a picture containing|picture)", re.IGNORECASE
)
TAG_RE = re.compile(r"<[^>]+>")

MAX_PARA = 500  # символов на абзац контекста
BEFORE, AFTER = 2, 1  # сколько абзацев брать до и после


@dataclass
class ImageContext:
    heading: str = ""
    before: list[str] = field(default_factory=list)
    after: list[str] = field(default_factory=list)
    caption: str = ""

    def as_prompt(self) -> str:
        parts = []
        if self.heading:
            parts.append(f"Раздел: {self.heading}")
        if self.caption:
            parts.append(f"Подпись: {self.caption}")
        if self.before:
            parts.append("Текст до картинки:\n" + "\n".join(self.before))
        if self.after:
            parts.append("Текст после картинки:\n" + "\n".join(self.after))
        return "\n\n".join(parts) or "Контекста нет."


@dataclass
class ImageRef:
    index: int  # номер рисунка, по порядку первого появления
    src: str  # путь как в md, относительно рабочей папки запроса
    lines: list[int]  # строки md, где картинка встречается (одна картинка может стоять дважды)
    context: ImageContext


def _text(line: str) -> str:
    """Строка без префиксов, html и картинок, схлопнутые пробелы."""
    line = PREFIX_RE.sub("", line)
    line = IMG_RE.sub("", line)
    line = TAG_RE.sub(" ", line)
    line = re.sub(r"\s+", " ", line).strip(" |*_\\")
    return "" if re.fullmatch(r"[-:| ]*", line) else line  # разделитель таблицы


def _context(lines: list[str], i: int, alt: str) -> ImageContext:
    ctx = ImageContext()
    for line in reversed(lines[:i]):
        m = HEADING_RE.match(PREFIX_RE.sub("", line))
        if m:
            ctx.heading = _text(m.group(1))[:MAX_PARA]
            break

    same = _text(lines[i])  # текст в той же строке, что и картинка
    before = [same] if same else []
    for line in reversed(lines[:i]):
        if len(before) > BEFORE or HEADING_RE.match(PREFIX_RE.sub("", line)):
            break
        if IMG_RE.search(line):
            break  # предыдущая картинка — текст выше относится к ней
        if t := _text(line):
            before.insert(0, t[:MAX_PARA])
    ctx.before = before[-BEFORE - (1 if same else 0) :]

    for line in lines[i + 1 :]:
        if len(ctx.after) >= AFTER or HEADING_RE.match(PREFIX_RE.sub("", line)):
            break
        if IMG_RE.search(line):
            break  # следующая картинка — её текст уже не про нас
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
