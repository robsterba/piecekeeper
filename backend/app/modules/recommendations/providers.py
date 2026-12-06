"""Pluggable narrative providers (plan §12 Phase 5).

Same pattern as the barcode lookup providers (§6): a provider is config, not
code. Any OpenAI-compatible chat endpoint works — local Ollama on RXPS
(``RECOMMENDATION_LLM_URL=http://rxps:11434/v1``) or a hosted API — selected
purely by environment, disabled by default with zero impact elsewhere.
"""

from typing import Protocol

import httpx

from app.core.config import get_settings


class NarrativeError(Exception):
    """The LLM call failed (network, auth, or malformed response)."""


class NarrativeProvider(Protocol):
    """The contract the worker's narrative task depends on."""

    model: str

    async def generate(self, system: str, prompt: str) -> str:
        """Return a short narrative; raises NarrativeError on failure."""
        ...


class OpenAICompatProvider:
    """Minimal OpenAI-compatible chat client (Ollama serves this API too).

    ``transport`` is a test seam: tests inject httpx.MockTransport to exercise
    request/response handling without a network.
    """

    def __init__(
        self,
        url: str,
        model: str,
        api_key: str = "",
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.url = url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.transport = transport

    async def generate(self, system: str, prompt: str) -> str:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.4,
            "max_tokens": 220,
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
                response = await client.post(
                    f"{self.url}/chat/completions", headers=headers, json=body
                )
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise NarrativeError(f"narrative provider failed: {exc}") from exc
        text = (content or "").strip()
        if not text:
            raise NarrativeError("narrative provider returned empty content")
        return text


def configured_provider() -> NarrativeProvider | None:
    """The provider selected by settings; None means narratives are disabled."""
    settings = get_settings()
    if not settings.recommendation_llm_url:
        return None
    return OpenAICompatProvider(
        url=settings.recommendation_llm_url,
        model=settings.recommendation_llm_model,
        api_key=settings.recommendation_llm_api_key,
        timeout=settings.recommendation_llm_timeout_seconds,
    )
