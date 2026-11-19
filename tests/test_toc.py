import subprocess

from app.steps.toc import W, _strip, _toc_style_ids
from tests.conftest import requires_pandoc
from tests.test_convert import post

STYLES = f"""<w:styles xmlns:w="{W}">
<w:style w:styleId="11"><w:name w:val="toc 1"/></w:style>
<w:style w:styleId="a6"><w:name w:val="TOC Heading"/></w:style>
<w:style w:styleId="1"><w:name w:val="heading 1"/></w:style>
</w:styles>""".encode()


def p(text, style=None):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}<w:r><w:t>{text}</w:t></w:r></w:p>"


def doc(*body):
    return f'<w:document xmlns:w="{W}"><w:body>{"".join(body)}</w:body></w:document>'.encode()


def test_style_ids_by_builtin_name():
    assert _toc_style_ids(STYLES) == {"11", "a6"}
    assert _toc_style_ids(None) == set()


def test_strip_sdt_block():
    sdt = (
        "<w:sdt><w:sdtPr><w:docPartObj><w:docPartGallery w:val='Table of Contents'/>"
        f"</w:docPartObj></w:sdtPr><w:sdtContent>{p('Оглавление')}{p('Раздел 2')}"
        "</w:sdtContent></w:sdt>"
    )
    out, n = _strip(doc(p("До"), sdt, p("Раздел", "1")), set())
    assert n == 2
    assert b"\xd0\x9e\xd0\xb3\xd0\xbb" not in out  # «Огл»
    assert "До".encode() in out and "Раздел".encode() in out


def test_strip_toc_styles_without_sdt():
    out, n = _strip(doc(p("Содержание", "a6"), p("Пункт 1", "11"), p("Текст", "1")), {"11", "a6"})
    assert n == 2
    assert "Пункт".encode() not in out and "Текст".encode() in out


def test_no_toc_untouched():
    xml = doc(p("Текст", "1"))
    assert _strip(xml, {"11"}) == (xml, 0)


def test_other_sdt_kept():
    sdt = (
        "<w:sdt><w:sdtPr><w:docPartObj><w:docPartGallery w:val='Cover Pages'/>"
        f"</w:docPartObj></w:sdtPr><w:sdtContent>{p('Титул')}</w:sdtContent></w:sdt>"
    )
    assert _strip(doc(sdt), set())[1] == 0


@requires_pandoc
def test_pandoc_toc_removed(client, tmp_path):
    """Оглавление, которое вставляет Word/pandoc (--toc), не попадает в md, заголовки — да."""
    out = tmp_path / "toc.docx"
    md = "# Раздел один\n\nтекст\n\n# Раздел два\n\nещё\n"
    subprocess.run(
        ["pandoc", "-f", "markdown", "--toc", "-o", str(out)], input=md.encode(), check=True
    )
    text = post(client, out.read_bytes(), describe_images="false").json()["markdown"]
    assert "Table of Contents" not in text and "](#" not in text
    assert text.count("Раздел один") == 1 and text.count("Раздел два") == 1
