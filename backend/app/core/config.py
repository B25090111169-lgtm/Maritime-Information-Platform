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


def _bool_env(name: str, fallback: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return fallback
    return raw in ("1", "true", "yes", "on")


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
    decision_agent_enabled: bool = False
    agent_max_steps: int = 5
    agent_max_llm_calls: int = 3
    agent_llm_timeout_seconds: float = 8.0
    agent_rate_limit: int = 6
    agent_rate_window_seconds: int = 60
    agent_state_secret: str | None = None
    # 知乎开放平台：热榜/搜索用 Access Secret，OAuth 登录用 App ID/Key，两套互不替代
    zhihu_enabled: bool = False
    zhihu_access_secret: str | None = None
    zhihu_base_url: str = "https://developer.zhihu.com/api/v1"
    zhihu_timeout_seconds: float = 10.0
    zhihu_rate_limit: int = 30
    zhihu_rate_window_seconds: int = 60
    zhihu_oauth_enabled: bool = False
    zhihu_oauth_app_id: str | None = None
    zhihu_oauth_app_key: str | None = None
    zhihu_oauth_redirect_uri: str | None = None
    zhihu_oauth_authorize_url: str = "https://openapi.zhihu.com/authorize"
    zhihu_oauth_token_url: str = "https://openapi.zhihu.com/access_token"
    zhihu_oauth_user_url: str = "https://openapi.zhihu.com/user"
    zhihu_oauth_success_redirect: str | None = None
    zhihu_session_secret: str | None = None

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

        agent_timeout = self.agent_llm_timeout_seconds
        if (
            isinstance(agent_timeout, bool)
            or not isinstance(agent_timeout, (int, float))
            or not math.isfinite(agent_timeout)
            or agent_timeout <= 0
        ):
            agent_timeout = 8.0
        object.__setattr__(self, "agent_llm_timeout_seconds", float(agent_timeout))
        # Hard ceilings: the loop must stay cheap and bounded even if an
        # operator sets an unreasonable environment value.
        object.__setattr__(self, "agent_max_steps", max(1, min(8, int(self.agent_max_steps))))
        object.__setattr__(self, "agent_max_llm_calls", max(1, min(5, int(self.agent_max_llm_calls))))
        object.__setattr__(self, "agent_rate_limit", max(1, int(self.agent_rate_limit)))
        object.__setattr__(
            self, "agent_rate_window_seconds", max(1, int(self.agent_rate_window_seconds))
        )
        object.__setattr__(
            self, "agent_state_secret", (self.agent_state_secret or "").strip() or None
        )

        for name in (
            "zhihu_access_secret",
            "zhihu_oauth_app_id",
            "zhihu_oauth_app_key",
            "zhihu_oauth_redirect_uri",
            "zhihu_oauth_success_redirect",
            "zhihu_session_secret",
        ):
            object.__setattr__(self, name, (getattr(self, name) or "").strip() or None)
        for name, fallback in (
            ("zhihu_base_url", "https://developer.zhihu.com/api/v1"),
            ("zhihu_oauth_authorize_url", "https://openapi.zhihu.com/authorize"),
            ("zhihu_oauth_token_url", "https://openapi.zhihu.com/access_token"),
            ("zhihu_oauth_user_url", "https://openapi.zhihu.com/user"),
        ):
            object.__setattr__(self, name, (getattr(self, name) or "").strip() or fallback)

        zhihu_timeout = self.zhihu_timeout_seconds
        if (
            isinstance(zhihu_timeout, bool)
            or not isinstance(zhihu_timeout, (int, float))
            or not math.isfinite(zhihu_timeout)
            or zhihu_timeout <= 0
        ):
            zhihu_timeout = 10.0
        object.__setattr__(self, "zhihu_timeout_seconds", float(zhihu_timeout))
        object.__setattr__(self, "zhihu_rate_limit", max(1, int(self.zhihu_rate_limit)))
        object.__setattr__(
            self, "zhihu_rate_window_seconds", max(1, int(self.zhihu_rate_window_seconds))
        )

    @property
    def zhihu_configured(self) -> bool:
        """Read-only Zhihu endpoints are usable."""
        return bool(self.zhihu_enabled and self.zhihu_access_secret)

    @property
    def zhihu_oauth_configured(self) -> bool:
        """OAuth login is usable: it needs App ID/Key, a redirect URI and a session key."""
        return bool(
            self.zhihu_enabled
            and self.zhihu_oauth_enabled
            and self.zhihu_oauth_app_id
            and self.zhihu_oauth_app_key
            and self.zhihu_oauth_redirect_uri
            and self.zhihu_session_secret
        )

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
        decision_agent_enabled=_bool_env("DECISION_AGENT_ENABLED"),
        agent_max_steps=_int_env("AGENT_MAX_STEPS", 5),
        agent_max_llm_calls=_int_env("AGENT_MAX_LLM_CALLS", 3),
        agent_llm_timeout_seconds=_float_env("AGENT_LLM_TIMEOUT_SECONDS", 8.0),
        agent_rate_limit=_int_env("AGENT_RATE_LIMIT", 6),
        agent_rate_window_seconds=_int_env("AGENT_RATE_WINDOW_SECONDS", 60),
        agent_state_secret=_opt_str_env("AGENT_STATE_SECRET"),
        zhihu_enabled=_bool_env("ZHIHU_ENABLED"),
        zhihu_access_secret=_opt_str_env("ZHIHU_ACCESS_SECRET"),
        zhihu_base_url=os.environ.get("ZHIHU_BASE_URL", "").strip()
        or "https://developer.zhihu.com/api/v1",
        zhihu_timeout_seconds=_float_env("ZHIHU_TIMEOUT_SECONDS", 10.0),
        zhihu_rate_limit=_int_env("ZHIHU_RATE_LIMIT", 30),
        zhihu_rate_window_seconds=_int_env("ZHIHU_RATE_WINDOW_SECONDS", 60),
        zhihu_oauth_enabled=_bool_env("ZHIHU_OAUTH_ENABLED"),
        zhihu_oauth_app_id=_opt_str_env("ZHIHU_OAUTH_APP_ID"),
        zhihu_oauth_app_key=_opt_str_env("ZHIHU_OAUTH_APP_KEY"),
        zhihu_oauth_redirect_uri=_opt_str_env("ZHIHU_OAUTH_REDIRECT_URI"),
        zhihu_oauth_authorize_url=os.environ.get("ZHIHU_OAUTH_AUTHORIZE_URL", "").strip()
        or "https://openapi.zhihu.com/authorize",
        zhihu_oauth_token_url=os.environ.get("ZHIHU_OAUTH_TOKEN_URL", "").strip()
        or "https://openapi.zhihu.com/access_token",
        zhihu_oauth_user_url=os.environ.get("ZHIHU_OAUTH_USER_URL", "").strip()
        or "https://openapi.zhihu.com/user",
        zhihu_oauth_success_redirect=_opt_str_env("ZHIHU_OAUTH_SUCCESS_REDIRECT"),
        zhihu_session_secret=_opt_str_env("ZHIHU_SESSION_SECRET"),
    )
