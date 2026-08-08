"""LLM provider abstraction.

Two operations are enough for this system:

    generate_text        - interviewer phrasing
    generate_structured  - anything the state machine consumes

`generate_structured` validates against a Pydantic model and retries on
malformed output. If it still fails, it raises `LLMError` and the caller
falls back to deterministic, curriculum-grounded behaviour - a temporary
model failure must never kill a live interview.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from ..config import get_settings
from ..logging_utils import log_event

T = TypeVar("T", bound=BaseModel)

Message = dict[str, str]

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


class LLMError(RuntimeError):
    """Raised when the provider cannot produce usable output."""


def _strip_fences(text: str) -> str:
    return _FENCE_RE.sub("", text.strip())


def _extract_json_object(text: str) -> str:
    """Pull the first balanced JSON object out of a model response."""
    cleaned = _strip_fences(text)
    start = cleaned.find("{")
    if start == -1:
        raise LLMError("no JSON object in model response")
    depth = 0
    in_string = False
    escaped = False
    for i in range(start, len(cleaned)):
        char = cleaned[i]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return cleaned[start : i + 1]
    raise LLMError("unbalanced JSON object in model response")


def schema_hint(model: type[BaseModel]) -> str:
    """Compact JSON-schema description injected into structured prompts."""
    schema = model.model_json_schema()
    schema.pop("title", None)
    return json.dumps(schema, ensure_ascii=False)


class LLMProvider(ABC):
    """Base class. Subclasses only implement `_chat`."""

    name: str = "base"
    available: bool = True

    @abstractmethod
    def _chat(
        self,
        messages: list[Message],
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> str:
        ...

    # -- public API ------------------------------------------------------

    def generate_text(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.7,
        max_tokens: int = 400,
    ) -> str:
        try:
            return self._chat(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=False,
            ).strip()
        except LLMError:
            raise
        except Exception as exc:  # noqa: BLE001 - provider SDKs raise broadly
            log_event("llm_error", provider=self.name, stage="text", error=str(exc))
            raise LLMError(str(exc)) from exc

    def generate_structured(
        self,
        messages: list[Message],
        schema_model: type[T],
        *,
        temperature: float = 0.3,
        max_tokens: int = 900,
    ) -> T:
        settings = get_settings()
        attempts = max(1, settings.llm_max_retries + 1)
        last_error: Exception | None = None

        prompt = list(messages)
        prompt.append(
            {
                "role": "system",
                "content": (
                    "Reply with a single JSON object and nothing else. "
                    "It must validate against this JSON Schema:\n"
                    f"{schema_hint(schema_model)}"
                ),
            }
        )

        for attempt in range(attempts):
            try:
                raw = self._chat(
                    prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=True,
                )
                return schema_model.model_validate_json(_extract_json_object(raw))
            except (ValidationError, LLMError, json.JSONDecodeError) as exc:
                last_error = exc
                log_event(
                    "llm_error",
                    provider=self.name,
                    stage="structured",
                    schema=schema_model.__name__,
                    attempt=attempt + 1,
                    error=str(exc)[:300],
                )
                if attempt + 1 < attempts:
                    prompt.append(
                        {
                            "role": "system",
                            "content": (
                                "Your previous reply was not valid for the schema. "
                                "Return ONLY the JSON object, no prose."
                            ),
                        }
                    )
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                log_event(
                    "llm_error",
                    provider=self.name,
                    stage="structured",
                    schema=schema_model.__name__,
                    attempt=attempt + 1,
                    error=str(exc)[:300],
                )

        raise LLMError(
            f"structured generation failed for {schema_model.__name__}: {last_error}"
        )


class NullProvider(LLMProvider):
    """Used when no LLM is configured.

    The interview still runs end to end on deterministic, curriculum-grounded
    questions - useful for offline demos and for judges without an API key.
    """

    name = "none"
    available = False

    def _chat(self, messages: list[Message], **_: Any) -> str:
        raise LLMError("no LLM provider configured")


def build_provider() -> LLMProvider:
    settings = get_settings()
    choice = (settings.llm_provider or "openai").strip().lower()

    if choice == "mock":
        from .mock_provider import MockProvider

        return MockProvider()

    if choice in ("none", "off", "disabled"):
        return NullProvider()

    if not settings.openai_api_key:
        log_event(
            "llm_provider_unavailable",
            reason="missing_api_key",
            provider=choice,
            note="falling back to deterministic curriculum-grounded questions",
        )
        return NullProvider()

    from .openai_provider import OpenAIProvider

    return OpenAIProvider()


_provider: LLMProvider | None = None


def get_provider() -> LLMProvider:
    global _provider
    if _provider is None:
        _provider = build_provider()
        log_event("llm_provider_ready", provider=_provider.name, available=_provider.available)
    return _provider


def reset_provider() -> None:
    """Test hook - forces the provider to be rebuilt from current settings."""
    global _provider
    _provider = None
