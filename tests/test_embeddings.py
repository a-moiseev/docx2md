import io
import re
import subprocess
import zipfile

from openpyxl import Workbook

from app.steps.xlsx import xlsx_to_markdown
from tests.conftest import requires_pandoc
from tests.test_convert import post

OBJ_RUN = (
    '<w:r><w:object xmlns:o="urn:schemas-microsoft-com:office:office">'
    '<o:OLEObject Type="Embed" ProgID="x" r:id="{rid}"/></w:object></w:r>'
)


def docx_from_md(md: str) -> bytes:
    return subprocess.run(
        ["pandoc", "-f", "markdown", "-t", "docx", "-o", "-"],
        input=md.encode(),
        capture_output=True,
        check=True,
    ).stdout


def xlsx_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Сигналы"
    ws.append(["код", "описание"])
    ws.append(["osa", "нет | на полке"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def with_embeds(host: bytes, embeds: dict[str, bytes]) -> bytes:
    """Appends OLE objects with embedded files to the first paragraph of host."""
    zin = zipfile.ZipFile(io.BytesIO(host))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item)
            if item.filename == "word/document.xml":
                runs = "".join(OBJ_RUN.format(rid=f"rIdE{i}") for i in range(len(embeds)))
                data = re.sub(rb"</w:p>", runs.encode() + b"</w:p>", data, count=1)
            if item.filename == "word/_rels/document.xml.rels":
                rels = "".join(
                    f'<Relationship Id="rIdE{i}" Type="http://schemas.openxmlformats.org/'
                    f'officeDocument/2006/relationships/package" Target="embeddings/{name}"/>'
                    for i, name in enumerate(embeds)
                )
                data = data.replace(b"</Relationships>", rels.encode() + b"</Relationships>")
            zout.writestr(item, data)
        for name, payload in embeds.items():
            zout.writestr(f"word/embeddings/{name}", payload)
    return out.getvalue()


@requires_pandoc
def test_embedded_docx_and_xlsx(client):
    inner = docx_from_md("# Внутренний\n\nТекст вложения\n")
    doc = with_embeds(
        docx_from_md("Описано в файле\n"),
        {"spec.docx": inner, "data.xlsx": xlsx_bytes(), "old.bin": b"x"},
    )
    r = post(client, doc)
    assert r.status_code == 200, r.text
    md, warnings = r.json()["markdown"], r.json()["warnings"]
    assert "Описано в файле[📎 attachment 1: spec.docx][📎 attachment 2: data.xlsx]" in md
    assert "## 📎 Attachment 1: spec.docx" in md
    assert "### Внутренний" in md  # the embedded document's heading is shifted by 2 levels
    assert "Текст вложения" in md
    assert "| osa | нет \\| на полке |" in md
    assert "## 📎 Attachment 3: old.bin" in md
    assert any("old.bin" in w and "not supported" in w for w in warnings)


def test_xlsx_to_markdown():
    md, warnings = xlsx_to_markdown(xlsx_bytes())
    assert md == "### Сигналы\n\n| код | описание |\n|---|---|\n| osa | нет \\| на полке |"
    assert warnings == []
