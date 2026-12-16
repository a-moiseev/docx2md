"""The app/filters/cleanup.lua filter: no formatting the agent does not need."""

import re
import subprocess

from PIL import Image

from tests.conftest import requires_pandoc
from tests.test_convert import post

pytestmark = requires_pandoc


def convert(client, md: str, cwd=None) -> str:
    docx = subprocess.run(
        ["pandoc", "-f", "markdown", "-t", "docx", "-o", "-"],
        input=md.encode(),
        capture_output=True,
        check=True,
        cwd=cwd,
    ).stdout
    r = post(client, docx, describe_images="false")
    assert r.status_code == 200, r.text
    return re.sub(r" {2,}", " ", r.json()["markdown"])  # no column alignment with spaces


def test_simple_table_is_markdown(client):
    md = convert(client, "| Раздел | Отметка |\n|:--|--:|\n| Портал | нет |\n")
    assert "<table" not in md and "style=" not in md
    assert "| Раздел | Отметка |" in md and "| Портал | нет |" in md


def test_complex_table_html_without_styling(client):
    grid = """
+---------------------+------------------------------+
| Раздел              | Описание                     |
+=====================+==============================+
| Приложение          | - товары                     |
|                     | - цены                       |
+---------------------+------------------------------+
"""
    md = convert(client, grid)
    assert "<table>" in md  # a list in a cell needs HTML
    assert "style=" not in md and "<colgroup>" not in md
    assert "<td>Приложение</td>" in md  # no <p> around a single paragraph
    assert "<li>товары</li>" in md


def test_headerless_table_first_row_is_head(client):
    md = convert(client, "-------- --------\n№        Кто\n1        IC\n-------- --------\n")
    lines = [line for line in md.splitlines() if line.startswith("|")]
    assert lines[0] == "| № | Кто |" and lines[2] == "| 1 | IC |"


def test_image_without_size(client, tmp_path):
    Image.new("RGB", (50, 50), "red").save(tmp_path / "a.png")
    md = convert(client, "текст\n\n![](a.png){width=3in height=3in}\n", cwd=tmp_path)
    assert "style=" not in md and "<img" not in md
    assert "![](./media/" in md


def test_single_cell_frame_unwrapped(client):
    frame = """
+------------------------------------------+
| Важно: для веб-портала ничего не меняем. |
+------------------------------------------+
"""
    md = convert(client, "до\n" + frame + "\nпосле\n")
    assert "|" not in md and "<table" not in md
    assert "Важно: для веб-портала ничего не меняем." in md


def test_single_column_table_kept(client):
    md = convert(client, "| Шаг |\n|---|\n| один |\n| два |\n")
    assert "| один |" in md and "| два |" in md


def test_empty_list_and_heading_dropped(client):
    md = convert(client, "# Раздел\n\n#\n\ntext\n\n-\n-\n\nконец\n")
    assert "# Раздел" in md and "\n#\n" not in md and not md.rstrip().endswith("#")
    assert "<li></li>" not in md and "\n-\n" not in md
    assert "text" in md and "конец" in md
