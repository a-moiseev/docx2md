import asyncio
import base64
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app.llm import ProviderNotConfigured, get_describer
from app.llm.anthropic import AnthropicDescriber
from app.llm.base import DescribeError


class FakeMessages:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.kwargs = resp, exc, None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        if self.exc:
            raise self.exc
        return self.resp


def resp(text="**Type:** diagram", stop="end_turn"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text=text)],
        stop_reason=stop,
        model="claude-haiku-5-5",
        usage=SimpleNamespace(input_tokens=1200, output_tokens=300),
    )


def run(describer, **kw):
    args = {
        "image": b"\x89PNG",
        "media_type": "image/png",
        "prompt": "P",
        "context": "C",
        "model": "m",
    }
    args.update(kw)
    return asyncio.run(describer.describe(**args))


def test_request_and_result():
    fake = FakeMessages(resp())
    d = AnthropicDescriber("claude-haiku-5-5", client=SimpleNamespace(messages=fake))
    out = run(d, model="claude-haiku-5-5")
    assert out.text == "**Type:** diagram" and out.input_tokens == 1200 and out.output_tokens == 300
    kw = fake.kwargs
    assert kw["model"] == "claude-haiku-5-5" and kw["system"] == "P"
    assert kw["output_config"] == {"effort": "low"}
    img, txt = kw["messages"][0]["content"]
    assert img["source"]["data"] == base64.standard_b64encode(b"\x89PNG").decode()
    assert img["source"]["media_type"] == "image/png"
    assert txt["text"].endswith("C")


def test_refusal_is_error():
    d = AnthropicDescriber("m", client=SimpleNamespace(messages=FakeMessages(resp(stop="refusal"))))
    with pytest.raises(DescribeError, match="refused"):
        run(d)


def test_truncated_marked():
    d = AnthropicDescriber(
        "m", client=SimpleNamespace(messages=FakeMessages(resp(stop="max_tokens")))
    )
    assert run(d).text.endswith("[description truncated at the length limit]")


def test_api_error_wrapped():
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    exc = anthropic.APIConnectionError(request=req)
    d = AnthropicDescriber("m", client=SimpleNamespace(messages=FakeMessages(exc=exc)))
    with pytest.raises(DescribeError, match="anthropic"):
        run(d)


def test_no_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("app.llm._cache", {})
    with pytest.raises(ProviderNotConfigured, match="ANTHROPIC_API_KEY"):
        get_describer("anthropic")


def test_unknown_provider():
    with pytest.raises(ProviderNotConfigured, match="unknown provider"):
        get_describer("gigachat")
