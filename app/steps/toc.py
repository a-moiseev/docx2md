"""Removes the Word table of contents before pandoc.

A TOC is useless to the agent: it duplicates the headings, and pandoc turns it into links with
page numbers. Removes the "Table of Contents" w:sdt block and paragraphs styled "toc N" /
"TOC Heading" (a TOC inserted as a field, without the block).
"""

import re
import zipfile
from pathlib import Path
from typing import cast

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
DOCUMENT = "word/document.xml"
TOC_STYLE = re.compile(
    r"toc \d|toc heading", re.IGNORECASE
)  # built-in names, independent of the UI language


def _toc_style_ids(styles: bytes | None) -> set[str]:
    if not styles:
        return set()
    root = etree.fromstring(styles)
    ids = set()
    for style in root.iterfind("w:style", NS):
        name = style.find("w:name", NS)
        sid = style.get(f"{{{W}}}styleId")
        if sid and name is not None and TOC_STYLE.fullmatch(name.get(f"{{{W}}}val", "")):
            ids.add(sid)
    return ids


def _xpath(el: etree._Element, expr: str) -> list[etree._Element]:
    """The expressions used here select elements only."""
    return cast(list[etree._Element], el.xpath(expr, namespaces=NS))


def _drop(el: etree._Element) -> None:
    parent = el.getparent()
    if parent is not None:
        parent.remove(el)


def _strip(xml: bytes, style_ids: set[str]) -> tuple[bytes, int]:
    root = etree.fromstring(xml)
    removed = 0
    for sdt in _xpath(
        root, ".//w:sdt[w:sdtPr/w:docPartObj/w:docPartGallery[@w:val='Table of Contents']]"
    ):
        removed += len(_xpath(sdt, ".//w:p"))
        _drop(sdt)
    for p in _xpath(root, ".//w:p[w:pPr/w:pStyle]"):
        style = p.find("w:pPr/w:pStyle", NS)
        if style is not None and style.get(f"{{{W}}}val") in style_ids:
            _drop(p)
            removed += 1
    if not removed:
        return xml, 0
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True), removed


def strip_toc(src: Path, dst: Path) -> int:
    """Copies docx src → dst without the TOC. Returns the number of removed paragraphs."""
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
