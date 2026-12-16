import base64

import openai
from openai.types.responses import ResponseInputParam

from app.llm.base import DescribeError, Description

MAX_TOKENS = 8000


class OpenAIDescriber:
    provider = "openai"

    def __init__(self, default_model: str, client: openai.AsyncOpenAI | None = None):
        self.default_model = default_model
        self.client = client or openai.AsyncOpenAI()

    async def describe(
        self, image: bytes, media_type: str, prompt: str, context: str, model: str
    ) -> Description:
        data_url = f"data:{media_type};base64,{base64.standard_b64encode(image).decode()}"
        input_: ResponseInputParam = [
            {
                "role": "user",
                "content": [
                    {"type": "input_image", "image_url": data_url, "detail": "auto"},
                    {"type": "input_text", "text": f"Context from the document:\n\n{context}"},
                ],
            }
        ]
        try:
            resp = await self.client.responses.create(
                model=model,
                instructions=prompt,
                max_output_tokens=MAX_TOKENS,
                input=input_,
            )
        except openai.APIError as e:
            raise DescribeError(f"openai: {e}") from e

        text = (resp.output_text or "").strip()
        if resp.status == "incomplete":
            reason = getattr(resp.incomplete_details, "reason", None)
            if reason == "content_filter" or not text:
                raise DescribeError(f"openai: no response ({reason})")
            text += "\n\n[description truncated at the length limit]"
        usage = resp.usage  # may be missing: then tokens are not counted
        return Description(
            text,
            resp.model,
            usage.input_tokens if usage else 0,
            usage.output_tokens if usage else 0,
        )
