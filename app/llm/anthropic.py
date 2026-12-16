import base64
from typing import Literal, cast

import anthropic
from anthropic.types import MessageParam

from app.llm.base import DescribeError, Description

MAX_TOKENS = 8000  # a 30-row table in a description takes a few thousand tokens
# prepare() only produces these formats
MediaType = Literal["image/jpeg", "image/png", "image/gif", "image/webp"]


class AnthropicDescriber:
    provider = "anthropic"

    def __init__(self, default_model: str, client: anthropic.AsyncAnthropic | None = None):
        self.default_model = default_model
        self.client = client or anthropic.AsyncAnthropic()

    async def describe(
        self, image: bytes, media_type: str, prompt: str, context: str, model: str
    ) -> Description:
        messages: list[MessageParam] = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": cast(MediaType, media_type),
                            "data": base64.standard_b64encode(image).decode(),
                        },
                    },
                    {"type": "text", "text": f"Context from the document:\n\n{context}"},
                ],
            }
        ]
        try:
            resp = await self.client.messages.create(
                model=model,
                max_tokens=MAX_TOKENS,
                # recognition and description need no reasoning
                output_config={"effort": "low"},
                system=prompt,
                messages=messages,
            )
        except anthropic.APIError as e:  # network, 4xx/5xx after the SDK's built-in retries
            raise DescribeError(f"anthropic: {e}") from e

        if resp.stop_reason == "refusal":
            raise DescribeError("anthropic: the model refused to describe the image")
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        if resp.stop_reason == "max_tokens":
            text += "\n\n[description truncated at the length limit]"
        return Description(text, resp.model, resp.usage.input_tokens, resp.usage.output_tokens)
