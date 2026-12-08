"""ASGI application factory.

Route order matters: ``/api/v1`` is mounted before any SPA fallback; unknown
``/api`` paths get a JSON 404 instead of the SPA shell.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Match

from .api.errors import ApiError, install_error_handlers
from .api.middleware import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from .api.routes import router
from .core.config import get_settings
from .services.submissions import RateLimiter

logging.basicConfig(level=logging.INFO)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="非洲建材出海决策知识库 API",
        version="1.0.0",
        docs_url="/docs",
        redoc_url=None,
    )
    app.state.rate_limiter = RateLimiter(
        settings.submission_rate_limit, settings.submission_rate_window_seconds
    )
    app.state.decision_rate_limiter = RateLimiter(
        settings.decision_rate_limit, settings.decision_rate_window_seconds
    )
    # The agent spends several model calls per request, so it gets its own,
    # tighter bucket instead of sharing the single-shot one.
    app.state.agent_rate_limiter = RateLimiter(
        settings.agent_rate_limit, settings.agent_rate_window_seconds
    )
    # Zhihu's daily quota is shared by every visitor, so the proxy needs its
    # own bucket on top of the response cache.
    app.state.zhihu_rate_limiter = RateLimiter(
        settings.zhihu_rate_limit, settings.zhihu_rate_window_seconds
    )
    app.state.settings = settings
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.submission_max_bytes)
    app.add_middleware(SecurityHeadersMiddleware)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST"],
            allow_headers=["content-type"],
            # The Zhihu login session lives in a cookie, so the browser must be
            # allowed to send it. Safe only because the origin list is explicit;
            # credentials with a wildcard origin is rejected by browsers anyway.
            allow_credentials=True,
        )
    install_error_handlers(app)
    app.include_router(router)

    @app.api_route(
        "/api/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
    )
    async def _api_fallback(request: Request, rest: str):  # type: ignore[unused-argument]
        current_route = request.scope.get("route")
        for registered in request.app.routes:
            if registered is current_route:
                continue
            match, _ = registered.matches(request.scope)
            if match == Match.PARTIAL:
                raise ApiError(405, "METHOD_NOT_ALLOWED", "请求方法不允许")
        raise ApiError(404, "NOT_FOUND", "接口不存在")

    return app


app = create_app()
