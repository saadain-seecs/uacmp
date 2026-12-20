from __future__ import annotations
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import AsyncIterator, Optional


class ProviderError(Exception):
    def __init__(self, message: str, status: int = 502, code: str = "provider_error"):
        super().__init__(message); self.message = message; self.status = status; self.code = code


class ProviderTimeout(ProviderError):
    def __init__(self, message: str = "The provider did not answer in time."):
        super().__init__(message, 504, "provider_timeout")


@dataclass
class TokenUsage:
    input_tokens: int
    output_tokens: int
    estimated: bool = False

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class ProviderResult:
    content: str
    usage: Optional[TokenUsage]
    finish_reason: str
    latency_ms: int


@dataclass
class StreamEvent:
    delta: str = ""
    usage: Optional[TokenUsage] = None   # set on the final event when the provider reports it
    finish_reason: Optional[str] = None
    done: bool = False


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


def estimate_usage(messages, content: str) -> TokenUsage:
    """Fallback when the provider gives no usage (FR-GW-07). The record is flagged as estimated."""
    return TokenUsage(sum(estimate_tokens(m.content) for m in messages), estimate_tokens(content) if content else 0, True)


class ProviderAdapter(ABC):
    provider: str
    base_url: str

    def __init__(self, timeout_s: float = 60.0):
        self.timeout_s = timeout_s

    @abstractmethod
    async def chat(self, req, model: str, api_key: str) -> ProviderResult: ...

    @abstractmethod
    def stream(self, req, model: str, api_key: str) -> AsyncIterator[StreamEvent]: ...

    @abstractmethod
    async def test_connection(self, api_key: str) -> bool: ...
