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
from ..services.zhihu_client import ZhihuClient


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


def get_agent_llm_client(
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> DecisionLLMClient | None:
    """Same endpoint as the single-shot client, but with its own shorter timeout.

    A conversational turn makes several calls, so each one must fail fast; the
    15s single-shot budget would stack up into a request the free Render
    instance cannot hold open.
    """
    if not settings.decision_llm_base_url or not settings.decision_llm_api_key:
        return None
    return HttpDecisionLLMClient(
        base_url=settings.decision_llm_base_url,
        api_key=settings.decision_llm_api_key,
        model=settings.decision_llm_model,
        timeout_seconds=settings.agent_llm_timeout_seconds,
    )


def get_zhihu_client(
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> ZhihuClient | None:
    """Return a configured Zhihu client, or None when the feature is off.

    None is a distinct state from "upstream returned nothing": routes turn it
    into an explicit 503 rather than an empty result set.
    """
    if not settings.zhihu_configured:
        return None
    assert settings.zhihu_access_secret is not None
    return ZhihuClient(
        access_secret=settings.zhihu_access_secret,
        base_url=settings.zhihu_base_url,
        timeout_seconds=settings.zhihu_timeout_seconds,
    )
