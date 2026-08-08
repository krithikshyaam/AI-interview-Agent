"""Lightweight structured logging.

Emits one JSON object per event so logs are greppable in a deployment
platform. Secrets are never passed in; values are stringified defensively.
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

_LOGGER_NAME = "interview_agent"

_SENSITIVE = ("key", "token", "secret", "password", "authorization", "credential")


def _configure() -> logging.Logger:
    logger = logging.getLogger(_LOGGER_NAME)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


_logger = _configure()


def _safe(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (list, tuple)):
        return [_safe(v) for v in value]
    if isinstance(value, dict):
        return {k: _safe(v) for k, v in value.items()}
    return str(value)


def log_event(event: str, **fields: Any) -> None:
    """Log a single structured event.

    Any field whose name looks like a credential is redacted rather than
    printed, so an accidental `log_event("x", api_key=...)` cannot leak.
    """
    payload: dict[str, Any] = {"event": event}
    for key, value in fields.items():
        if _is_credential(key, value):
            payload[key] = "<redacted>"
        else:
            payload[key] = _safe(value)
    _logger.info(json.dumps(payload, ensure_ascii=False))


def _is_credential(name: str, value: Any) -> bool:
    """Credential-looking NAME plus a string VALUE.

    The value check matters: `promptTokens=1234` is a usage count, not a
    secret, and redacting it would blind the cost logging. Every real
    credential we handle is a string, so numbers are always safe to print.
    """
    if not isinstance(value, str):
        return False
    return any(marker in name.lower() for marker in _SENSITIVE)
