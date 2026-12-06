"""FastAPI dependencies: one short-lived session per request."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from ..core.clock import Clock, SystemClock
from ..core.config import Settings, get_settings
from ..db.session import get_session_factory
from ..services.decision_llm import DecisionLLMClient, HttpDecisionLLMClient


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


def get_decision_llm_client(
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> DecisionLLMClient | None:
    """Return configured HTTP LLM client, or None when API key/base URL is absent."""
    if not settings.decision_llm_base_url or not settings.decision_llm_api_key:
        return None
    return HttpDecisionLLMClient(
        base_url=settings.decision_llm_base_url,
        api_key=settings.decision_llm_api_key,
        model=settings.decision_llm_model,
        timeout_seconds=settings.decision_llm_timeout_seconds,
    )
