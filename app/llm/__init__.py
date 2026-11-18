import os

from app import settings
from app.llm.base import Describer, ProviderNotConfigured

_cache: dict[str, Describer] = {}


def get_describer(provider: str) -> Describer:
    """Провайдер по имени; клиенты создаются один раз на процесс."""
    if provider in _cache:
        return _cache[provider]
    if provider == "anthropic":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise ProviderNotConfigured("не задан ANTHROPIC_API_KEY")
        from app.llm.anthropic import AnthropicDescriber

        _cache[provider] = AnthropicDescriber(settings.ANTHROPIC_MODEL)
    else:
        raise ProviderNotConfigured(f"неизвестный провайдер: {provider}")
    return _cache[provider]
