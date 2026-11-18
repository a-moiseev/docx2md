"""Общий интерфейс описания картинок. Провайдер — один класс с методом describe."""

from dataclasses import dataclass
from typing import Protocol


@dataclass
class Description:
    text: str
    model: str
    input_tokens: int
    output_tokens: int


class DescribeError(Exception):
    """Картинку не удалось описать (ошибка API, отказ модели). Документ при этом не падает."""


class ProviderNotConfigured(Exception):
    """Нет ключа или провайдер неизвестен."""


class Describer(Protocol):
    provider: str
    default_model: str

    async def describe(
        self, image: bytes, media_type: str, prompt: str, context: str, model: str
    ) -> Description: ...


class UnknownProvider(ProviderNotConfigured):
    pass
