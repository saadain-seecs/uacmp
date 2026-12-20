from __future__ import annotations
import asyncio, random, time
from .base import ProviderAdapter, ProviderError, ProviderResult, StreamEvent, TokenUsage, estimate_tokens

_REPLIES = [
    "Here is a short summary of what you asked: the key points are the scope, the cost drivers and the next review date.",
    "Understood. I would start by splitting the work into two parts, then check the numbers against last month before sharing.",
    "The main risk is spend growing faster than the plan allows. Set a limit per person and review the weekly report.",
    "Short answer: yes. Longer answer: it depends on how many requests you expect and which model handles them.",
]


class MockAdapter(ProviderAdapter):
    """Offline stand-in used for demos and tests. Reports usage exactly like a real provider would,
    so costs, limits and alerts behave the same. Selected when the provider key starts with 'mock-'."""

    def __init__(self, provider: str, timeout_s: float = 60.0):
        super().__init__(timeout_s); self.provider = provider

    def _reply(self, req) -> str:
        last = req.messages[-1].content.strip().replace("\n", " ")
        random.seed(hash(last) & 0xFFFF)
        text = f"[{self.provider} demo] " + random.choice(_REPLIES)
        if req.max_tokens: text = text[: req.max_tokens * 4]
        return text

    def _usage(self, req, text) -> TokenUsage:
        return TokenUsage(sum(estimate_tokens(m.content) for m in req.messages) + 3, estimate_tokens(text))

    async def chat(self, req, model, api_key):
        t0 = time.monotonic()
        if "__fail__" in req.messages[-1].content: raise ProviderError("Provider answered 500: simulated failure")
        await asyncio.sleep(random.uniform(0.05, 0.25))
        text = self._reply(req)
        return ProviderResult(text, self._usage(req, text), "stop", int((time.monotonic() - t0) * 1000))

    async def stream(self, req, model, api_key):
        if "__fail__" in req.messages[-1].content: raise ProviderError("Provider answered 500: simulated failure")
        text = self._reply(req)
        for w in text.split(" "):
            await asyncio.sleep(0.02)
            yield StreamEvent(delta=w + " ")
        yield StreamEvent(usage=self._usage(req, text), finish_reason="stop", done=True)

    async def test_connection(self, api_key):
        return True
