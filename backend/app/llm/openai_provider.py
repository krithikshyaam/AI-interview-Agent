"""OpenAI-compatible chat-completions provider.

Works against OpenAI itself and against any gateway that speaks the same
protocol (Groq, OpenRouter, Together, a hackathon-provided gateway, a local
vLLM/Ollama server) by setting `LLM_BASE_URL`.

We use plain `json_object` response format plus schema-in-prompt validation
rather than provider-specific strict structured outputs, because not every
compatible gateway implements `json_schema`. Validation and retries live in
`provider.LLMProvider.generate_structured`.
"""

from __future__ import annotations

from ..config import get_settings
from ..logging_utils import log_event
from .provider import LLMError, LLMProvider, Message


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self) -> None:
        settings = get_settings()
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - dependency is pinned
            raise LLMError("openai package is not installed") from exc

        kwargs: dict = {
            "api_key": settings.openai_api_key,
            "timeout": settings.llm_timeout_seconds,
            "max_retries": 0,  # retries are handled by the base class
        }
        if settings.llm_base_url:
            kwargs["base_url"] = settings.llm_base_url

        self._client = OpenAI(**kwargs)
        self._model = settings.llm_model
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self.available = True
        log_event(
            "llm_client_created",
            provider=self.name,
            model=self._model,
            base_url=settings.llm_base_url or "default",
        )

    def _chat(
        self,
        messages: list[Message],
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> str:
        kwargs: dict = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            completion = self._client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001 - SDK raises many shapes
            # Some gateways reject response_format or max_tokens; retry bare.
            if json_mode or "max_tokens" in str(exc):
                try:
                    completion = self._client.chat.completions.create(
                        model=self._model,
                        messages=messages,
                        temperature=temperature,
                    )
                except Exception as inner:  # noqa: BLE001
                    raise LLMError(str(inner)) from inner
            else:
                raise LLMError(str(exc)) from exc

        # Token accounting: the endpoint is unauthenticated by design, so this
        # is the only way to see what the deployment is actually spending.
        # Grep the logs for "llm_usage" to total it up.
        usage = getattr(completion, "usage", None)
        if usage is not None:
            prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
            completion_tokens = getattr(usage, "completion_tokens", 0) or 0
            self._prompt_tokens += prompt_tokens
            self._completion_tokens += completion_tokens
            log_event(
                "llm_usage",
                model=self._model,
                promptTokens=prompt_tokens,
                completionTokens=completion_tokens,
                sessionPromptTokens=self._prompt_tokens,
                sessionCompletionTokens=self._completion_tokens,
            )

        choices = getattr(completion, "choices", None)
        if not choices:
            raise LLMError("model returned no choices")
        content = choices[0].message.content
        if not content:
            raise LLMError("model returned empty content")
        return content
