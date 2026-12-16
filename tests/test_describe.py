import asyncio
import io

from PIL import Image

from app import settings
from app.llm.base import DescribeError, Description
from app.steps.describe import describe_images
from app.steps.images import find_images


def png(w, h, color="red", fmt="PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, fmt)
    return buf.getvalue()


class FakeDescriber:
    provider = "fake"
    default_model = "fake-1"

    def __init__(self, fail_on=()):
        self.calls, self.active, self.max_active, self.fail_on = [], 0, 0, fail_on

    async def describe(self, image, media_type, prompt, context, model):
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        await asyncio.sleep(0.01)
        self.active -= 1
        self.calls.append((media_type, Image.open(io.BytesIO(image)).size, context))
        if any(f"before the image:\n{f}" in context for f in self.fail_on):
            raise DescribeError("fake: broken")
        return Description(f"description {len(self.calls)}", model, 100, 10)


def run(md, files, tmp_path, describer, concurrency=None):
    (tmp_path / "media").mkdir()
    for name, data in files.items():
        (tmp_path / "media" / name).write_bytes(data)
    refs = find_images(md)
    return asyncio.run(describe_images(refs, tmp_path, describer, "fake-1", "P", concurrency))


def test_prepare_skip_dedupe(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "IMAGE_MAX_SIDE", 1000)
    md = "\n\n".join(
        f'Текст {n}\n\n<img src="./media/{n}" />'
        for n in ["big.png", "icon.png", "copy.png", "pic.bmp", "x.emf", "nofile.png"]
    )
    md += '\n\n<img src="http://example.com/a.png" />'
    files = {
        "big.png": png(2000, 500),
        "icon.png": png(32, 32),
        "copy.png": png(2000, 500),  # same bytes, another name
        "pic.bmp": png(300, 200, "blue", "BMP"),
        "x.emf": b"\x01\x00\x00\x00 not an image",
    }
    fake = FakeDescriber()
    results, usage = run(md, files, tmp_path, fake)
    by = {r.ref.src.rsplit("/", 1)[-1]: r for r in results}

    assert by["big.png"].description and by["pic.bmp"].description
    assert by["copy.png"].duplicate_of == by["big.png"].ref.index
    assert "too small" in by["icon.png"].skipped
    assert "format" in by["x.emf"].skipped
    assert "not found" in by["nofile.png"].skipped
    assert "external" in by["a.png"].skipped

    calls = sorted(fake.calls)
    assert calls[0][0] == "image/png" and calls[0][1] == (300, 200)  # BMP -> PNG
    assert calls[1][1] == (1000, 250)  # downscaled to IMAGE_MAX_SIDE
    assert (usage.described, usage.failed, usage.input_tokens, usage.output_tokens) == (
        2,
        0,
        200,
        20,
    )


def test_concurrency_and_failure(tmp_path):
    names = [f"i{n}.png" for n in range(10)]
    md = "\n\n".join(f'Картинка {n}\n\n<img src="./media/{n}" />' for n in names)
    files = {n: png(200, 100, (i * 20, 0, 0)) for i, n in enumerate(names)}
    fake = FakeDescriber(fail_on=["Картинка i3.png"])
    results, usage = run(md, files, tmp_path, fake, concurrency=3)
    assert fake.max_active <= 3 and len(fake.calls) == 10
    assert usage.described == 9 and usage.failed == 1
    failed = [r for r in results if r.skipped]
    assert len(failed) == 1 and "broken" in failed[0].skipped


def test_max_images(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MAX_IMAGES", 3)
    names = [f"i{n}.png" for n in range(5)]
    md = "\n\n".join(f'<img src="./media/{n}" />' for n in names)
    files = {n: png(200, 100, (i * 40, 0, 0)) for i, n in enumerate(names)}
    fake = FakeDescriber()
    results, usage = run(md, files, tmp_path, fake)
    assert len(fake.calls) == 3 and usage.described == 3
    assert sum("more than 3 images" in (r.skipped or "") for r in results) == 2
