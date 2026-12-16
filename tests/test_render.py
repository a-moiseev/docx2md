import subprocess

from PIL import Image

from app.steps.describe import APPENDIX, ImageResult, render_descriptions
from app.steps.images import find_images
from tests.conftest import requires_pandoc
from tests.test_convert import post

MD = """## Раздел

> СЕЙЧАС:
>
> <img src="./media/a.png" style="w" />

- пункт списка <img src="./media/b.png" />

| AS IS | TO BE |
|---|---|
| <img src="./media/c.png" /> | <img src="./media/a.png" /> |

<img src="./media/d.png" />
<img src="./media/e.png" />
"""


def results():
    refs = {r.src.rsplit("/", 1)[-1]: r for r in find_images(MD)}
    return [
        ImageResult(refs["a.png"], description="**Type:** A\n\nline 2"),
        ImageResult(refs["b.png"], description="B"),
        ImageResult(refs["c.png"], description="C"),
        ImageResult(refs["d.png"], duplicate_of=1),
        ImageResult(refs["e.png"], skipped="too small"),
    ]


def test_render():
    out = render_descriptions(MD, results())
    assert "<img" not in out
    # in a quote: a nested quote block right below the image
    assert (
        "> [🖼 Figure 1]\n>\n> > **🖼 Figure 1**\n> >\n> > **Type:** A\n> >\n> > line 2\n>\n" in out
    )
    # in a list: with the item's indentation
    assert "- пункт списка [🖼 Figure 2]\n\n  > **🖼 Figure 2**\n  >\n  > B\n" in out
    # in a table: markers, descriptions in a section at the end
    assert "| [🖼 Figure 3] | [🖼 Figure 1, description above] |" in out
    assert out.index(APPENDIX) < out.index("> **🖼 Figure 3**\n>\n> C")
    assert "[🖼 Figure 4, same as Figure 1]" in out
    assert "[🖼 Figure 5: not described, too small]" in out


def png_docx(tmp_path) -> bytes:
    img = tmp_path / "pic.png"
    Image.new("RGB", (300, 200), "red").save(img)
    md = f"## Раздел про ценники\n\nТекст до\n\n![]({img}){{width=2in}}\n\nТекст после\n"
    return subprocess.run(
        ["pandoc", "-f", "markdown", "-t", "docx", "-o", "-", f"--resource-path={tmp_path}"],
        input=md.encode(),
        capture_output=True,
        check=True,
    ).stdout


@requires_pandoc
def test_api_describes_images(client, tmp_path):
    r = post(client, png_docx(tmp_path))
    assert r.status_code == 200, r.text
    body = r.json()
    assert "[🖼 Figure 1]" in body["markdown"] and "<img" not in body["markdown"]
    assert "> **Summary:** Section: Раздел про ценники" in body["markdown"]
    assert body["images"][0]["description"].startswith("**Type:** test")
    assert body["usage"] == {
        "provider": "fake",
        "model": "fake-1",
        "input_tokens": 10,
        "output_tokens": 5,
        "described": 1,
        "failed": 0,
    }
    assert body["prompt_version"] == "describe_image.v1"


@requires_pandoc
def test_api_without_describe(client, tmp_path):
    r = post(client, png_docx(tmp_path), describe_images="false")
    body = r.json()
    assert "![](./media/" in body["markdown"] and body["images"] == [] and body["usage"] is None


def test_api_provider_errors(client, monkeypatch):
    from app import api
    from app.llm import get_describer

    monkeypatch.setattr(api, "get_describer", get_describer)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("app.llm._cache", {})
    r = post(client, b"PK\x03\x04", provider="openai")
    assert r.status_code == 503 and "OPENAI_API_KEY" in r.json()["detail"]
    assert post(client, b"PK\x03\x04", provider="gigachat").status_code == 400
