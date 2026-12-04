"""Runtime configuration shared by the app, Alembic and the maintenance CLI."""

from __future__ import annotations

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


@dataclass(frozen=True)
class Settings:
    database_url: str = DEFAULT_DATABASE_URL
    timezone: str = DEFAULT_TIMEZONE
    cors_origins: tuple[str, ...] = ()
    submission_rate_limit: int = 5
    submission_rate_window_seconds: int = 60
    submission_max_bytes: int = 32 * 1024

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
    )
