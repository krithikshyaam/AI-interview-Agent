"""Application configuration.

Every tunable lives here so a judge (or a Live Steer change) can find it in one
place. Secrets come from the environment only - never from code.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repository root: backend/app/config.py -> backend/app -> backend -> <root>
REPO_ROOT = Path(__file__).resolve().parents[2]

# Load .env from the repo root and from backend/ if present.
load_dotenv(REPO_ROOT / ".env")
load_dotenv(REPO_ROOT / "backend" / ".env")

DEFAULT_PROVIDER = "openai"
DEFAULT_MODEL = "gpt-4o-mini"


def _clean(value: str) -> str:
    """Strip whitespace and stray quotes from an environment value."""
    return value.strip().strip('"').strip("'").strip()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    # --- LLM -------------------------------------------------------------
    llm_provider: str = DEFAULT_PROVIDER   # openai | mock | none
    openai_api_key: str | None = None
    llm_base_url: str | None = None        # any OpenAI-compatible gateway
    llm_model: str = DEFAULT_MODEL
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 2

    # --- Interview rules (enforced in code, never by the model) ----------
    min_substantive_questions: int = 8
    min_curriculum_days: int = 4
    max_questions: int = 12

    # --- Safety limits ---------------------------------------------------
    max_message_chars: int = 20_000        # hard reject above this
    truncate_message_chars: int = 6_000    # what we actually send to the LLM

    # --- Server ----------------------------------------------------------
    cors_origins: str = "*"
    host: str = "0.0.0.0"
    port: int = 8000

    # --- Data ------------------------------------------------------------
    data_dir: str | None = None

    # -- validators -------------------------------------------------------

    @field_validator("openai_api_key", "llm_base_url", mode="before")
    @classmethod
    def _strip_optional(cls, value: object) -> object:
        """Trim whitespace around credentials and URLs.

        A key pasted into `.env` or exported in a shell often carries a
        trailing space or newline. Left in place it becomes an illegal HTTP
        header value, which surfaces as an opaque "Connection error" instead
        of a clear 401 - so it is stripped here once, for every provider.
        """
        if isinstance(value, str):
            return _clean(value) or None
        return value

    @field_validator("llm_provider", mode="before")
    @classmethod
    def _strip_provider(cls, value: object) -> object:
        if isinstance(value, str):
            return _clean(value).lower() or DEFAULT_PROVIDER
        return value

    @field_validator("llm_model", mode="before")
    @classmethod
    def _strip_model(cls, value: object) -> object:
        if isinstance(value, str):
            return _clean(value) or DEFAULT_MODEL
        return value

    # -- derived paths ----------------------------------------------------

    @property
    def resolved_data_dir(self) -> Path:
        return Path(self.data_dir).resolve() if self.data_dir else REPO_ROOT

    @property
    def curriculum_path(self) -> Path:
        return self.resolved_data_dir / "curriculum.json"

    @property
    def candidates_path(self) -> Path:
        return self.resolved_data_dir / "candidates.json"

    @property
    def cors_origin_list(self) -> list[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
