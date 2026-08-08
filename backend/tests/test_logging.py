"""Structured logging must never print a credential - but must print counts.

The logger binds `sys.stdout` when its handler is created at import time, so
pytest's `capsys` (which swaps `sys.stdout` afterwards) never sees the output.
We attach our own handler to the logger instead, which is also closer to how a
log shipper would consume these records.
"""

from __future__ import annotations

import json
import logging

import pytest

from app.logging_utils import log_event


@pytest.fixture
def records() -> list[dict]:
    captured: list[dict] = []

    class Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(json.loads(record.getMessage()))

    logger = logging.getLogger("interview_agent")
    handler = Capture()
    logger.addHandler(handler)
    try:
        yield captured
    finally:
        logger.removeHandler(handler)


def test_string_credentials_are_redacted(records):
    log_event(
        "test_event",
        api_key="sk-proj-supersecret",
        authorization="Bearer abc123",
        access_token="tok_live_abc",
        password="hunter2",
    )
    record = records[-1]
    for field in ("api_key", "authorization", "access_token", "password"):
        assert record[field] == "<redacted>"
    assert "supersecret" not in json.dumps(record)


def test_numeric_token_counts_are_not_redacted(records):
    """Regression: `promptTokens` matched the 'token' marker and was redacted,
    which silently blinded the cost logging."""
    log_event("test_event", promptTokens=1234, completionTokens=567)
    record = records[-1]
    assert record["promptTokens"] == 1234
    assert record["completionTokens"] == 567


def test_ordinary_fields_pass_through(records):
    log_event("test_event", sessionId="abc-123", curriculumDay=10, daysCovered=[7, 10])
    record = records[-1]
    assert record["sessionId"] == "abc-123"
    assert record["curriculumDay"] == 10
    assert record["daysCovered"] == [7, 10]
    assert record["event"] == "test_event"
