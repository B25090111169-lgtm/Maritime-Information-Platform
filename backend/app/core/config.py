"""Runtime configuration shared by the app, Alembic and the maintenance CLI."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_URL = "sqlite:///./var/dev.sqlite3"
DEFAULT_TIMEZONE = "Asia/Shanghai"


def _int_env(name: str, fallback: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return fallback
    try:
        return int(raw)
    except ValueError:
        return fallback


def _float_env(name: str, fallback: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return fallback
    try:
        value = float(raw)
    except ValueError:
        return fallback
    return value if math.isfinite(value) else fallback


def _opt_str_env(name: str) -> str | None:
    raw = os.environ.get(name, "").strip()
    return raw or None


@dataclass(frozen=True)
class Settings:
    database_url: str = DEFAULT_DATABASE_URL
    timezone: str = DEFAULT_TIMEZONE
    cors_origins: tuple[str, ...] = ()
    submission_rate_limit: int = 5
    submission_rate_window_seconds: int = 60
    submission_max_bytes: int = 32 * 1024
    decision_llm_base_url: str | None = None
    decision_llm_api_key: str | None = None
    decision_llm_model: str = "deepseek-chat"
    decision_llm_timeout_seconds: float = 15.0
    decision_rate_limit: int = 20
    decision_rate_window_seconds: int = 60
    decision_question_max_chars: int = 2000
    decision_max_candidates: int = 8

    def __post_init__(self) -> None:
        base_url = (self.decision_llm_base_url or "").strip() or None
        api_key = (self.decision_llm_api_key or "").strip() or None
        model = (self.decision_llm_model or "").strip() or "deepseek-chat"

        timeout = self.decision_llm_timeout_seconds
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout):
            clamped_timeout = 15.0
        elif timeout <= 0:
            clamped_timeout = 0.5
        else:
            clamped_timeout = float(timeout)

        object.__setattr__(self, "decision_llm_base_url", base_url)
        object.__setattr__(self, "decision_llm_api_key", api_key)
        object.__setattr__(self, "decision_llm_model", model)
        object.__setattr__(self, "decision_llm_timeout_seconds", clamped_timeout)
        object.__setattr__(self, "decision_rate_limit", max(1, int(self.decision_rate_limit)))
        object.__setattr__(
            self, "decision_rate_window_seconds", max(1, int(self.decision_rate_window_seconds))
        )
        object.__setattr__(
            self, "decision_question_max_chars", max(1, int(self.decision_question_max_chars))
        )
        object.__setattr__(self, "decision_max_candidates", max(1, int(self.decision_max_candidates)))

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def resolved_database_url(self) -> str:
        """Resolve a relative SQLite file path against ``backend/``."""
        url = self.database_url
        if not url.startswith("sqlite:///"):
            return url
        raw_path = url[len("sqlite:///") :]
        if raw_path.startswith("/") or raw_path == ":memory:":
            return url
        absolute = (BACKEND_ROOT / raw_path).resolve()
        return f"sqlite:///{absolute}"


def get_settings() -> Settings:
    origins = tuple(
        origin.strip()
        for origin in os.environ.get("CORS_ORIGINS", "").split(",")
        if origin.strip()
    )
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "").strip() or DEFAULT_DATABASE_URL,
        timezone=os.environ.get("APP_TIMEZONE", "").strip() or DEFAULT_TIMEZONE,
        cors_origins=origins,
        submission_rate_limit=_int_env("SUBMISSION_RATE_LIMIT", 5),
        submission_rate_window_seconds=_int_env("SUBMISSION_RATE_WINDOW_SECONDS", 60),
        submission_max_bytes=_int_env("SUBMISSION_MAX_BYTES", 32 * 1024),
        decision_llm_base_url=_opt_str_env("DECISION_LLM_BASE_URL"),
        decision_llm_api_key=_opt_str_env("DECISION_LLM_API_KEY"),
        decision_llm_model=os.environ.get("DECISION_LLM_MODEL", "").strip() or "deepseek-chat",
        decision_llm_timeout_seconds=_float_env("DECISION_LLM_TIMEOUT_SECONDS", 15.0),
        decision_rate_limit=_int_env("DECISION_RATE_LIMIT", 20),
        decision_rate_window_seconds=_int_env("DECISION_RATE_WINDOW_SECONDS", 60),
        decision_question_max_chars=_int_env("DECISION_QUESTION_MAX_CHARS", 2000),
        decision_max_candidates=_int_env("DECISION_MAX_CANDIDATES", 8),
    )
