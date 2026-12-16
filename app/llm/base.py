"""Common image description interface. A provider is one class with a describe method."""

from dataclasses import dataclass
from typing import Protocol


@dataclass
class Description:
    text: str
    model: str
    input_tokens: int
    output_tokens: int


class DescribeError(Exception):
    """The image could not be described (API error, model refusal). The document still converts."""


class ProviderNotConfigured(Exception):
    """No API key, or the provider is unknown."""


class Describer(Protocol):
    provider: str
    default_model: str

    async def describe(
        self, image: bytes, media_type: str, prompt: str, context: str, model: str
    ) -> Description: ...


class UnknownProvider(ProviderNotConfigured):
    pass
