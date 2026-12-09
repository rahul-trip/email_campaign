"""A chat-completions client for any OpenAI-compatible endpoint.

Anthropic, OpenAI, Gemini, GitHub Copilot, Ollama and hosts such as Groq or Together all accept
the same request shape, so one adapter covers them and a preset supplies each one's address and
quirks. Ported from the legacy ``agent/providers/copywriter/llm_copywriter.py`` with the same
presets; the difference is that it now returns token counts, which the meter turns into cost.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from outbound.providers.errors import ProviderError
from outbound.providers.http import HttpClient, require_api_key
from outbound.providers.ports import LlmResult

LLM_TIMEOUT_SECONDS = 90.0  # a long reply from a large model is slow, not broken


@dataclass(frozen=True)
class Preset:
    base_url: str
    needs_key: bool = True
    json_mode: bool = True  # whether the endpoint accepts ``response_format``
    headers: dict[str, str] = field(default_factory=dict)


PRESETS: dict[str, Preset] = {
    # Anthropic's compatibility layer ignores ``response_format``; the prompt asks for JSON.
    "anthropic": Preset("https://api.anthropic.com/v1", json_mode=False),
    "openai": Preset("https://api.openai.com/v1"),
    "gemini": Preset("https://generativelanguage.googleapis.com/v1beta/openai"),
    "ollama": Preset("http://localhost:11434/v1", needs_key=False),
    # Copilot's endpoint also wants these two headers or it rejects the request.
    "github_copilot": Preset(
        "https://api.githubcopilot.com",
        json_mode=False,
        headers={"Editor-Version": "vscode/1.85.0", "Copilot-Integration-Id": "vscode-chat"},
    ),
    "openai_compatible": Preset(""),  # the caller must supply base_url
}


def _with_version(preset: str, base_url: str) -> str:
    """Anthropic's and OpenAI's endpoints live under ``/v1``: a bare host gets it, so
    ``https://api.anthropic.com`` does not post to a path that does not exist."""
    if preset in ("anthropic", "openai") and base_url and httpx.URL(base_url).path in ("", "/"):
        return f"{base_url}/v1"
    return base_url


def _refuses_temperature(error: ProviderError) -> bool:
    """A 400 saying the model takes no temperature ("deprecated", "not supported")."""
    return error.status_code == 400 and "temperature" in error.body.lower()


class OpenAiCompatibleLlm:
    def __init__(
        self,
        preset: str,
        model: str,
        api_key: str = "",
        *,
        base_url: str = "",
        temperature: float | None = 0.7,
        max_tokens: int = 4_000,
        reasoning_effort: str = "",
        client: httpx.Client | None = None,
    ) -> None:
        self.name = preset
        selected = PRESETS.get(preset)
        if selected is None:
            raise ProviderError(preset, f"unknown LLM provider; choose from {sorted(PRESETS)}")
        if not model:
            raise ProviderError(preset, "no model is set (LLM_MODEL)")
        address = _with_version(preset, base_url.strip().rstrip("/")) or selected.base_url
        if not address:
            raise ProviderError(preset, "this provider has no default address; set LLM_BASE_URL")

        headers = dict(selected.headers)
        if selected.needs_key:
            key = require_api_key(preset, api_key)
            headers["Authorization"] = f"Bearer {key}"
            if preset == "anthropic":  # its OpenAI-compatible layer also takes its own headers
                headers["x-api-key"] = key
                headers["anthropic-version"] = "2023-06-01"

        self.model = model
        self._json_mode = selected.json_mode
        # None: the model takes no temperature (Anthropic's newer models refuse one), so it is
        # never sent, whatever a call asks for. Also set once the endpoint refuses it.
        self._temperature = temperature
        self._no_temperature = temperature is None
        self.drop_refused_temperature = True  # False: let the refusal through (save checks)
        self._max_tokens = max_tokens
        self.slot = ""  # the faster-model slot it serves, named in "reply cut off" reports
        self.max_tokens = max_tokens  # read by the "reply cut off" issue report
        self._reasoning_effort = reasoning_effort.strip().lower()
        self._http = HttpClient(
            preset,
            address,
            headers=headers,
            timeout=LLM_TIMEOUT_SECONDS,
            client=client,
        )

    def complete(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LlmResult:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens or self._max_tokens,
        }
        if json_mode and self._json_mode:
            body["response_format"] = {"type": "json_object"}
        if self._reasoning_effort:
            body["reasoning"] = {"effort": self._reasoning_effort}
        if not self._no_temperature:
            body["temperature"] = self._temperature if temperature is None else temperature
        try:
            payload = self._http.post_object("/chat/completions", body)
        except ProviderError as error:
            if not self.drop_refused_temperature or "temperature" not in body:
                raise
            if not _refuses_temperature(error):
                raise
            # The model does not take a temperature: ask once more without, and stop sending it.
            self._no_temperature = True
            del body["temperature"]
            payload = self._http.post_object("/chat/completions", body)
        return self._parse(payload)

    def _parse(self, payload: Any) -> LlmResult:
        try:
            text = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError(self.name, "unexpected reply shape from the model") from None
        if payload["choices"][0].get("finish_reason") == "length":
            # Reasoning models spend output tokens thinking first, so a low cap cuts the answer.
            raise ProviderError(
                self.name, "the reply was cut off at the token limit; raise LLM_MAX_TOKENS"
            )
        if not isinstance(text, str) or not text.strip():
            raise ProviderError(self.name, "the model returned an empty reply")
        usage = payload.get("usage") or {}
        return LlmResult(
            text=text,
            provider=self.name,
            model=str(payload.get("model") or self.model),
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
        )
