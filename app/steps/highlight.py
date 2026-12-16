"""Text highlight colors, which pandoc loses.

Word stores highlighting in run properties: w:highlight (marker, a named color)
or w:shd (shading, hex; Google Docs exports this). At best pandoc outputs
<span class="mark"> without a color, and it ignores shading entirely.

Before pandoc: wrap adjacent runs of the same color in text markers and remove
the highlighting. After pandoc: markers → <mark data-color="...">…</mark>.
"""

import re
import zipfile
from pathlib import Path

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
OPEN = "⟦mark:{}⟧"
CLOSE = "⟦/mark⟧"
MARKER_RE = re.compile(r"⟦mark:([#\w]+)⟧|⟦/mark⟧")
PARTS = re.compile(r"word/(document|footnotes|endnotes|header\d*|footer\d*)\.xml")


def _q(tag: str) -> str:
    return f"{{{W}}}{tag}"


def _is_near_white(hex_color: str) -> bool:
    return all(int(hex_color[i : i + 2], 16) >= 0xF0 for i in (0, 2, 4))


def _run_color(run) -> str | None:
    """Highlight color of a run; removes the highlighting from its properties."""
    rpr = run.find("w:rPr", NS)
    if rpr is None:
        return None
    color = None
    hl = rpr.find("w:highlight", NS)
    if hl is not None:
        val = hl.get(_q("val"), "")
        if val not in ("none", "white", ""):
            color = val
        rpr.remove(hl)
    shd = rpr.find("w:shd", NS)
    if shd is not None:
        fill = shd.get(_q("fill"), "").lower()
        if color is None and re.fullmatch(r"[0-9a-f]{6}", fill) and not _is_near_white(fill):
            color = "#" + fill
        rpr.remove(shd)
    return color


def _marker_run(text: str):
    r = etree.Element(_q("r"))
    t = etree.SubElement(r, _q("t"))
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return r


def _has_text(run) -> bool:
    return any((t.text or "").strip() for t in run.iter(_q("t")))


def _is_object(run) -> bool:
    return next(run.iter(_q("drawing"), _q("pict"), _q("object")), None) is not None


# do not break a highlight: Word's auxiliary markup
TRANSPARENT = {_q("proofErr"), _q("bookmarkStart"), _q("bookmarkEnd")}


def _mark_part(xml: bytes) -> tuple[bytes, int]:
    root = etree.fromstring(xml)
    count = 0
    # group adjacent runs of one parent (paragraph, hyperlink, revision) with the same color.
    # A group starts and ends with a run that has visible text: otherwise <mark> would wrap
    # empty runs, line breaks and images.
    parents = {p for r in root.iter(_q("r")) if (p := r.getparent()) is not None}
    for parent in parents:
        groups = []
        cur: tuple[str, etree._Element, etree._Element] | None = None  # color, first, last
        for child in list(parent):
            if child.tag in TRANSPARENT:
                continue
            if child.tag != _q("r") or _is_object(child):
                c, text = None, True  # a hyperlink, revision or image breaks the group
                if child.tag == _q("r"):
                    _run_color(child)
            else:
                c, text = _run_color(child), _has_text(child)
            if not text:
                continue  # a run without text neither starts, ends nor breaks a group
            if c and cur and c == cur[0]:
                cur = (c, cur[1], child)
                continue
            if cur:
                groups.append(cur)
            cur = (c, child, child) if c else None
        if cur:
            groups.append(cur)
        for c, first, last in groups:
            first.addprevious(_marker_run(OPEN.format(c)))
            last.addnext(_marker_run(CLOSE))
            count += 1
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True), count


def mark_highlights(src: Path, dst: Path) -> int:
    """Copies docx src → dst with markers around highlights. Returns the number of highlights."""
    total = 0
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item)
            if PARTS.fullmatch(item.filename):
                data, n = _mark_part(data)
                total += n
            zout.writestr(item, data)
    return total


def render_marks(markdown: str) -> str:
    def repl(m: re.Match) -> str:
        return f'<mark data-color="{m.group(1)}">' if m.group(1) else "</mark>"

    return MARKER_RE.sub(repl, markdown)
