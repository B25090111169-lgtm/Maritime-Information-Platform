"""FastAPI dependencies: one short-lived session per request."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy.orm import Session

from ..core.clock import Clock, SystemClock
from ..core.config import Settings, get_settings
from ..db.session import get_session_factory


def get_session() -> Iterator[Session]:
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def get_clock() -> Clock:
    return SystemClock()


def get_settings_dep() -> Settings:
    return get_settings()
