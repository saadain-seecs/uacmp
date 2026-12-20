from __future__ import annotations
import json, time
import httpx
from .base import ProviderAdapter, ProviderError, ProviderResult, ProviderTimeout, StreamEvent, TokenUsage


def _raise_for(resp: httpx.Response) -> None:
    if resp.status_code >= 400:
        try:
            msg = resp.json().get("error", {}).get("message") or resp.text[:200]
        except Exception:
            msg = resp.text[:200]
        raise ProviderError(f"Provider answered {resp.status_code}: {msg}")


class OpenAICompatAdapter(ProviderAdapter):
    """OpenAI Chat Completions format. DeepSeek uses the same shape, so it subclasses this."""
    provider = "openai"
    base_url = "https://api.openai.com/v1"
    models_path = "/models"
    chat_path = "/chat/completions"

    def _payload(self, req, model: str, stream: bool) -> dict:
        p = {"model": model, "messages": [m.model_dump() for m in req.messages]}
        if req.max_tokens: p["max_tokens"] = req.max_tokens
        if req.temperature is not None: p["temperature"] = req.temperature
        if stream:
            p["stream"] = True
            p["stream_options"] = {"include_usage": True}   # final chunk then carries usage
        return p

    @staticmethod
    def parse_usage(raw: dict | None) -> TokenUsage | None:
        if not raw or raw.get("prompt_tokens") is None: return None
        return TokenUsage(int(raw["prompt_tokens"]), int(raw.get("completion_tokens") or 0))

    def _headers(self, api_key: str) -> dict:
        return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    async def chat(self, req, model, api_key):
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout_s, connect=5)) as c:
                r = await c.post(self.base_url + self.chat_path, headers=self._headers(api_key), json=self._payload(req, model, False))
        except httpx.TimeoutException:
            raise ProviderTimeout()
        except httpx.HTTPError as e:
            raise ProviderError(f"Could not reach the provider: {e.__class__.__name__}")
        _raise_for(r)
        data = r.json()
        try:
            choice = data["choices"][0]
            content = choice["message"].get("content") or ""
        except (KeyError, IndexError):
            raise ProviderError("The provider returned an answer in an unexpected format.")
        return ProviderResult(content, self.parse_usage(data.get("usage")), choice.get("finish_reason") or "stop",
                              int((time.monotonic() - t0) * 1000))

    async def stream(self, req, model, api_key):
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout_s, connect=5)) as c:
                async with c.stream("POST", self.base_url + self.chat_path, headers=self._headers(api_key),
                                    json=self._payload(req, model, True)) as r:
                    if r.status_code >= 400:
                        await r.aread(); _raise_for(r)
                    usage = None; finish = None
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"): continue
                        body = line[5:].strip()
                        if body == "[DONE]": break
                        try: chunk = json.loads(body)
                        except json.JSONDecodeError: continue
                        if chunk.get("usage"): usage = self.parse_usage(chunk["usage"])
                        for ch in chunk.get("choices") or []:
                            if ch.get("finish_reason"): finish = ch["finish_reason"]
                            d = (ch.get("delta") or {}).get("content")
                            if d: yield StreamEvent(delta=d)
                    yield StreamEvent(usage=usage, finish_reason=finish or "stop", done=True)
        except httpx.TimeoutException:
            raise ProviderTimeout()
        except httpx.HTTPError as e:
            raise ProviderError(f"Could not reach the provider: {e.__class__.__name__}")

    async def test_connection(self, api_key):
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(15, connect=5)) as c:
                r = await c.get(self.base_url + self.models_path, headers=self._headers(api_key))
            return r.status_code == 200
        except httpx.HTTPError:
            return False


class OpenAIAdapter(OpenAICompatAdapter):
    provider = "openai"


class DeepSeekAdapter(OpenAICompatAdapter):
    provider = "deepseek"
    base_url = "https://api.deepseek.com"
    # Cache hit/miss prompt tokens are reported separately by DeepSeek; v1 prices all input at one rate.
