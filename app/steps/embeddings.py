"""Вложенные документы (OLE): docx/xlsx внутри docx.

Word хранит вложение в word/embeddings/, а в тексте — w:object с превью в EMF.
pandoc отдаёт только превью. До pandoc заменяем объект текстовым маркером и достаём
файл; после pandoc маркер → ссылка, а содержимое вложения — разделом в конце документа.
"""

import re
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
MARKER = "⟦embed:{}⟧"
MARKER_RE = re.compile(r"⟦embed:(\d+)⟧")


@dataclass
class Embedded:
    index: int
    name: str
    data: bytes


def _rels(zin: zipfile.ZipFile) -> dict[str, str]:
    root = etree.fromstring(zin.read("word/_rels/document.xml.rels"))
    return {r.get("Id", ""): r.get("Target", "") for r in root.iter(f"{{{PKG_RELS}}}Relationship")}


def _embedded_target(obj, rels: dict[str, str]) -> str | None:
    for el in obj.iter():
        target = rels.get(el.get(f"{{{R}}}id", ""), "")
        if target.startswith("embeddings/"):
            return target
    return None


def extract_embeddings(src, dst) -> list[Embedded]:
    """Копирует docx src → dst, заменяя вложенные объекты маркерами. Возвращает вложения."""
    found: list[Embedded] = []
    with zipfile.ZipFile(src) as zin:
        rels = _rels(zin) if "word/_rels/document.xml.rels" in zin.namelist() else {}
        doc = etree.fromstring(zin.read("word/document.xml"))
        for run in list(doc.iter(f"{{{W}}}r")):
            obj = run.find(f"{{{W}}}object")
            target = _embedded_target(obj, rels) if obj is not None else None
            if target is None:
                continue
            index = len(found) + 1
            found.append(Embedded(index, PurePosixPath(target).name, zin.read(f"word/{target}")))
            for child in list(run):
                run.remove(child)
            etree.SubElement(run, f"{{{W}}}t").text = MARKER.format(index)

        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = zin.read(item)
                if item.filename == "word/document.xml":
                    data = etree.tostring(
                        doc, xml_declaration=True, encoding="UTF-8", standalone=True
                    )
                zout.writestr(item, data)
    return found


def render_embeds(markdown: str, parts: list[tuple[Embedded, str | None]]) -> str:
    """Маркеры → ссылки; содержимое вложений — разделами в конце."""
    names = {e.index: e.name for e, _ in parts}
    markdown = MARKER_RE.sub(
        lambda m: f"[📎 вложение {m.group(1)}: {names.get(int(m.group(1)), '?')}]", markdown
    )
    for e, content in parts:
        body = (
            content.strip() if content else "_Содержимое не извлечено: формат не поддерживается._"
        )
        markdown += f"\n\n---\n\n## 📎 Вложение {e.index}: {e.name}\n\n{body}\n"
    return markdown
