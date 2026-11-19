"""Удаление оглавления Word до pandoc.

Агенту оглавление бесполезно: дублирует заголовки, а pandoc превращает его в ссылки с номерами
страниц. Удаляем блок w:sdt «Table of Contents» и абзацы стилей «toc N» / «TOC Heading»
(оглавление, вставленное полем без блока).
"""

import re
import zipfile
from pathlib import Path

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
DOCUMENT = "word/document.xml"
TOC_STYLE = re.compile(r"toc \d|toc heading", re.I)  # встроенные имена, не зависят от языка


def _toc_style_ids(styles: bytes | None) -> set[str]:
    if not styles:
        return set()
    root = etree.fromstring(styles)
    ids = set()
    for style in root.iterfind("w:style", NS):
        name = style.find("w:name", NS)
        if name is not None and TOC_STYLE.fullmatch(name.get(f"{{{W}}}val", "")):
            ids.add(style.get(f"{{{W}}}styleId"))
    return ids


def _strip(xml: bytes, style_ids: set[str]) -> tuple[bytes, int]:
    root = etree.fromstring(xml)
    removed = 0
    for sdt in root.xpath(
        ".//w:sdt[w:sdtPr/w:docPartObj/w:docPartGallery[@w:val='Table of Contents']]",
        namespaces=NS,
    ):
        removed += len(sdt.xpath(".//w:p", namespaces=NS))
        sdt.getparent().remove(sdt)
    for p in root.xpath(".//w:p[w:pPr/w:pStyle]", namespaces=NS):
        if p.find("w:pPr/w:pStyle", NS).get(f"{{{W}}}val") in style_ids:
            p.getparent().remove(p)
            removed += 1
    if not removed:
        return xml, 0
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True), removed


def strip_toc(src: Path, dst: Path) -> int:
    """Копирует docx src → dst без оглавления. Возвращает число удалённых абзацев."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        names = set(zin.namelist())
        styles = zin.read("word/styles.xml") if "word/styles.xml" in names else None
        style_ids = _toc_style_ids(styles)
        removed = 0
        for item in zin.infolist():
            data = zin.read(item)
            if item.filename == DOCUMENT:
                data, removed = _strip(data, style_ids)
            zout.writestr(item, data)
    return removed
