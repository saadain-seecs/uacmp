from __future__ import annotations
import json, time
import httpx
from .base import ProviderAdapter, ProviderError, ProviderResult, ProviderTimeout, StreamEvent, TokenUsage
from .openai_compat import _raise_for


class GeminiAdapter(ProviderAdapter):
    provider = "gemini"
    base_url = "https://generativelanguage.googleapis.com/v1beta"

    def _headers(self, key): return {"x-goog-api-key": key, "Content-Type": "application/json"}

    def _payload(self, req) -> dict:
        system = "\n".join(m.content for m in req.messages if m.role == "system")
        contents = [{"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
                    for m in req.messages if m.role != "system"]
        p: dict = {"contents": contents}
        if system: p["systemInstruction"] = {"parts": [{"text": system}]}
        cfg = {}
        if req.max_tokens: cfg["maxOutputTokens"] = req.max_tokens
        if req.temperature is not None: cfg["temperature"] = req.temperature
        if cfg: p["generationConfig"] = cfg
        return p

    @staticmethod
    def parse_usage(raw: dict | None) -> TokenUsage | None:
        if not raw or raw.get("promptTokenCount") is None: return None
        # Thinking tokens are billed as output but reported separately from candidatesTokenCount.
        out = int(raw.get("candidatesTokenCount") or 0) + int(raw.get("thoughtsTokenCount") or 0)
        return TokenUsage(int(raw["promptTokenCount"]), out)

    @staticmethod
    def _text(data: dict) -> tuple[str, str | None]:
        cands = data.get("candidates") or []
        if not cands: return "", None
        parts = (cands[0].get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if not p.get("thought")), cands[0].get("finishReason")

    async def chat(self, req, model, api_key):
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout_s, connect=5)) as c:
                r = await c.post(f"{self.base_url}/models/{model}:generateContent", headers=self._headers(api_key), json=self._payload(req))
        except httpx.TimeoutException:
            raise ProviderTimeout()
        except httpx.HTTPError as e:
            raise ProviderError(f"Could not reach the provider: {e.__class__.__name__}")
        _raise_for(r)
        data = r.json()
        text, finish = self._text(data)
        return ProviderResult(text, self.parse_usage(data.get("usageMetadata")), (finish or "STOP").lower(),
                              int((time.monotonic() - t0) * 1000))

    async def stream(self, req, model, api_key):
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(self.timeout_s, connect=5)) as c:
                async with c.stream("POST", f"{self.base_url}/models/{model}:streamGenerateContent?alt=sse",
                                    headers=self._headers(api_key), json=self._payload(req)) as r:
                    if r.status_code >= 400:
                        await r.aread(); _raise_for(r)
                    usage = None; finish = None
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"): continue
                        try: chunk = json.loads(line[5:].strip())
                        except json.JSONDecodeError: continue
                        if chunk.get("usageMetadata"): usage = self.parse_usage(chunk["usageMetadata"])
                        text, fr = self._text(chunk)
                        if fr: finish = fr.lower()
                        if text: yield StreamEvent(delta=text)
                    yield StreamEvent(usage=usage, finish_reason=finish or "stop", done=True)
        except httpx.TimeoutException:
            raise ProviderTimeout()
        except httpx.HTTPError as e:
            raise ProviderError(f"Could not reach the provider: {e.__class__.__name__}")

    async def test_connection(self, api_key):
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(15, connect=5)) as c:
                r = await c.get(f"{self.base_url}/models", headers=self._headers(api_key))
            return r.status_code == 200
        except httpx.HTTPError:
            return False
