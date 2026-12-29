"""A small client for Google's Gemini models (the generateContent API): text for the chat, pictures for try-ons. No Google package needed."""
import asyncio
import logging
import re

import httpx

log = logging.getLogger("darzi.gemini")
BASE_URL = "https://generativelanguage.googleapis.com"


class GeminiError(Exception):
    """kind: key | quota | billing | model | blocked | network | other. str(e) is a plain message for the shop's staff."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


def _raise_for(r: httpx.Response, model: str) -> None:
    if r.status_code == 200:
        return
    try:
        error = r.json().get("error") or {}
        detail = str(error.get("message") or "")
    except (ValueError, AttributeError):
        detail = ""
    low = detail.lower()
    if r.status_code in (401, 403) or "api key" in low or "api_key" in low:
        raise GeminiError("key", "Google didn't accept the Gemini key. Copy it again from Google AI Studio.")
    if r.status_code == 429 and re.search(r"limit:\s*0\b", low):
        raise GeminiError("billing", f"Google needs billing turned on before {model} can be used. In Google AI Studio, open "
                                     "your project's billing page and add a card.")
    if r.status_code == 429:
        raise GeminiError("quota", "The Gemini limit is used up for now. It works again after a while.")
    if r.status_code == 404:
        raise GeminiError("model", f"Google doesn't have a model called {model!r}. Check the Gemini model names in .env.")
    raise GeminiError("other", f"Gemini answered with an error ({r.status_code}). {detail}".strip()[:300])


class Gemini:
    def __init__(self, key: str, model: str, base_url: str = BASE_URL, timeout: float = 40,
                 transport: httpx.AsyncBaseTransport | None = None, retry_busy: bool = True):
        self.key, self.model = key, model
        self.base_url, self.timeout, self.transport = base_url.rstrip("/"), timeout, transport
        self.retry_busy = retry_busy        # off when another model is ready to answer instead

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.base_url, headers={"x-goog-api-key": self.key},
                                 timeout=httpx.Timeout(self.timeout, connect=10), transport=self.transport)

    async def _send(self, method: str, path: str, body: dict | None = None) -> dict:
        for attempt in (1, 2):
            try:
                async with self._client() as c:
                    r = await c.request(method, path, json=body)
            except (httpx.HTTPError, UnicodeError) as e:    # UnicodeError: strange characters pasted in the key
                if isinstance(e, UnicodeError):
                    raise GeminiError("key", "The Gemini key has characters that don't belong there. Copy it again.")
                if attempt == 1 and isinstance(e, httpx.ConnectError):
                    await asyncio.sleep(0.5)
                    continue
                raise GeminiError("network", "Couldn't reach Google. Check the internet connection.")
            if r.status_code in (500, 502, 503, 504) and attempt == 1 and self.retry_busy:
                await asyncio.sleep(1)
                continue
            _raise_for(r, self.model)
            try:
                data = r.json()
            except ValueError:
                data = None
            if not isinstance(data, dict):
                raise GeminiError("other", "Gemini sent an answer that couldn't be read.")
            return data
        raise GeminiError("other", "Gemini is busy.")     # not reached

    async def check(self) -> None:
        """Is the key good and does the model exist? Costs nothing."""
        await self._send("GET", f"/v1beta/models/{self.model}")

    async def generate(self, system: str, contents: list[dict], tools: list[dict]) -> dict:
        """One turn. Returns the model's content exactly as received: Gemini needs its thought signatures back."""
        body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
                "generationConfig": {"maxOutputTokens": 4096}}
        if tools:
            body["tools"] = [{"functionDeclarations": tools}]
        if self.model.startswith("gemini-3"):
            body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": "low"}      # quick replies
        for attempt in (1, 2):
            data = await self._send("POST", f"/v1beta/models/{self.model}:generateContent", body)
            if (data.get("promptFeedback") or {}).get("blockReason"):
                raise GeminiError("blocked", "Gemini wouldn't answer that message.")
            candidate = (data.get("candidates") or [{}])[0]
            content = candidate.get("content") or {}
            if content.get("parts"):
                return {**content, "role": "model"}
            reason = candidate.get("finishReason")
            log.info("Gemini sent no answer (%s)", reason)
            if reason in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"):
                raise GeminiError("blocked", "Gemini wouldn't answer that message.")
        raise GeminiError("other", "Gemini sent an empty answer.")

    async def picture(self, parts: list[dict], ratio: str) -> list[dict]:
        """Makes one picture. Returns the parts of the answer; the picture is in one of them."""
        body = {"contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": ratio, "imageSize": "1K"}}}
        data = await self._send("POST", f"/v1beta/models/{self.model}:generateContent", body)
        candidate = (data.get("candidates") or [{}])[0]
        reason = str(candidate.get("finishReason") or "")
        parts = (candidate.get("content") or {}).get("parts") or []
        if (data.get("promptFeedback") or {}).get("blockReason") or (not parts and reason not in ("", "STOP", "MAX_TOKENS")):
            log.info("Gemini refused a picture (%s)", reason or data.get("promptFeedback"))
            raise GeminiError("blocked", "Gemini refused to make this picture. Try a different photo.")
        return parts
