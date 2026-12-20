from ..config import settings
from .base import ProviderAdapter
from .gemini import GeminiAdapter
from .mock import MockAdapter
from .openai_compat import DeepSeekAdapter, OpenAIAdapter

_ADAPTERS = {"openai": OpenAIAdapter, "gemini": GeminiAdapter, "deepseek": DeepSeekAdapter}
PROVIDERS = tuple(_ADAPTERS)


class ProviderRegistry:
    """The only place that knows the list of providers. Adding one = a new adapter class + price rows (NFR-EXT-01)."""

    def register(self, name: str, cls) -> None:
        _ADAPTERS[name] = cls

    def get(self, provider: str, api_key: str = "") -> ProviderAdapter:
        if settings.mock_providers or api_key.startswith("mock-"):
            return MockAdapter(provider, settings.provider_timeout_s)
        return _ADAPTERS[provider](settings.provider_timeout_s)


registry = ProviderRegistry()
