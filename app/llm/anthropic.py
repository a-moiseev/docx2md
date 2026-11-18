import base64

import anthropic

from app.llm.base import Description, DescribeError

MAX_TOKENS = 8000  # таблица на 30 строк в описании — несколько тысяч токенов


class AnthropicDescriber:
    provider = "anthropic"

    def __init__(self, default_model: str, client: anthropic.AsyncAnthropic | None = None):
        self.default_model = default_model
        self.client = client or anthropic.AsyncAnthropic()

    async def describe(
        self, image: bytes, media_type: str, prompt: str, context: str, model: str
    ) -> Description:
        try:
            resp = await self.client.messages.create(
                model=model,
                max_tokens=MAX_TOKENS,
                # распознавание и описание — не задача на рассуждение
                output_config={"effort": "low"},
                system=prompt,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": base64.standard_b64encode(image).decode(),
                                },
                            },
                            {"type": "text", "text": f"Контекст из документа:\n\n{context}"},
                        ],
                    }
                ],
            )
        except anthropic.APIError as e:  # сеть, 4xx/5xx после встроенных ретраев SDK
            raise DescribeError(f"anthropic: {e}") from e

        if resp.stop_reason == "refusal":
            raise DescribeError("anthropic: модель отказалась описывать картинку")
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        if resp.stop_reason == "max_tokens":
            text += "\n\n[описание обрезано по лимиту длины]"
        return Description(text, resp.model, resp.usage.input_tokens, resp.usage.output_tokens)
