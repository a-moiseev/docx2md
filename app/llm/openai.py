import base64

import openai

from app.llm.base import Description, DescribeError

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
        try:
            resp = await self.client.responses.create(
                model=model,
                instructions=prompt,
                max_output_tokens=MAX_TOKENS,
                input=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_image", "image_url": data_url},
                            {"type": "input_text", "text": f"Контекст из документа:\n\n{context}"},
                        ],
                    }
                ],
            )
        except openai.APIError as e:
            raise DescribeError(f"openai: {e}") from e

        text = (resp.output_text or "").strip()
        if resp.status == "incomplete":
            reason = getattr(resp.incomplete_details, "reason", None)
            if reason == "content_filter" or not text:
                raise DescribeError(f"openai: ответ не получен ({reason})")
            text += "\n\n[описание обрезано по лимиту длины]"
        return Description(text, resp.model, resp.usage.input_tokens, resp.usage.output_tokens)
