import asyncio
import base64
from types import SimpleNamespace

import httpx
import openai
import pytest

from app.llm import ProviderNotConfigured, get_describer
from app.llm.base import DescribeError
from app.llm.openai import OpenAIDescriber


class FakeResponses:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.kwargs = resp, exc, None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        if self.exc:
            raise self.exc
        return self.resp


def resp(text="**Type:** diagram", status="completed", reason=None):
    return SimpleNamespace(
        output_text=text,
        status=status,
        incomplete_details=SimpleNamespace(reason=reason) if reason else None,
        model="gpt-6-luna",
        usage=SimpleNamespace(input_tokens=900, output_tokens=250),
    )


def describer(fake):
    return OpenAIDescriber("gpt-6-luna", client=SimpleNamespace(responses=fake))


def run(d):
    return asyncio.run(
        d.describe(
            image=b"\xff\xd8", media_type="image/jpeg", prompt="P", context="C", model="gpt-6-luna"
        )
    )


def test_request_and_result():
    fake = FakeResponses(resp())
    out = run(describer(fake))
    assert (out.text, out.model, out.input_tokens, out.output_tokens) == (
        "**Type:** diagram",
        "gpt-6-luna",
        900,
        250,
    )
    kw = fake.kwargs
    assert kw["instructions"] == "P" and kw["model"] == "gpt-6-luna"
    img, txt = kw["input"][0]["content"]
    b64 = base64.standard_b64encode(b"\xff\xd8").decode()
    assert img == {
        "type": "input_image",
        "image_url": f"data:image/jpeg;base64,{b64}",
        "detail": "auto",
    }
    assert txt["type"] == "input_text" and txt["text"].endswith("C")


def test_no_usage():
    r = resp()
    r.usage = None
    out = run(describer(FakeResponses(r)))
    assert (out.text, out.input_tokens, out.output_tokens) == ("**Type:** diagram", 0, 0)


def test_truncated_marked():
    out = run(describer(FakeResponses(resp(status="incomplete", reason="max_output_tokens"))))
    assert out.text.endswith("[description truncated at the length limit]")


def test_content_filter_is_error():
    with pytest.raises(DescribeError, match="content_filter"):
        run(describer(FakeResponses(resp(text="", status="incomplete", reason="content_filter"))))


def test_api_error_wrapped():
    exc = openai.APIConnectionError(request=httpx.Request("POST", "https://api.openai.com"))
    with pytest.raises(DescribeError, match="openai"):
        run(describer(FakeResponses(exc=exc)))


def test_no_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("app.llm._cache", {})
    with pytest.raises(ProviderNotConfigured, match="OPENAI_API_KEY"):
        get_describer("openai")
