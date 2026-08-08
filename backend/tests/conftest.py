"""Shared test fixtures.

Every test runs against the deterministic mock LLM provider, so the suite
never makes a paid API request and always produces the same result.
"""

from __future__ import annotations

import json
import os

import pytest

# Must be set before app.config is imported anywhere.
os.environ["LLM_PROVIDER"] = "mock"
os.environ.pop("OPENAI_API_KEY", None)

from app.config import REPO_ROOT, get_settings  # noqa: E402
from app.curriculum.loader import get_curriculum  # noqa: E402
from app.interview.store import sessions  # noqa: E402
from app.llm.provider import reset_provider  # noqa: E402
from app.models.candidate import Candidate  # noqa: E402


@pytest.fixture(autouse=True)
def clean_state():
    get_settings.cache_clear()
    reset_provider()
    sessions.clear()
    yield
    sessions.clear()


@pytest.fixture(scope="session")
def raw_candidates() -> list[dict]:
    with open(REPO_ROOT / "candidates.json", encoding="utf-8") as handle:
        return json.load(handle)["candidates"]


@pytest.fixture
def candidate_by_id(raw_candidates):
    def _get(candidate_id: str) -> dict:
        for entry in raw_candidates:
            if entry["member"]["id"] == candidate_id:
                return entry
        raise KeyError(candidate_id)

    return _get


@pytest.fixture
def sarah(candidate_by_id) -> Candidate:
    """CAND-001: Senior Data Engineer, one skipped day, one 3-attempt day."""
    return Candidate.model_validate(candidate_by_id("CAND-001"))


@pytest.fixture
def curriculum():
    return get_curriculum()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)
