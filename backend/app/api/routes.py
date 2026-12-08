"""HTTP layer: parsing, status codes, dependency wiring. No domain rules here."""

from __future__ import annotations

import logging
import time
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.clock import Clock
from ..core.config import Settings
from ..repositories import content as repo
from ..schemas.decision_agent import DecisionAgentRequest
from ..schemas.decision_assistant import DecisionAssistantRequest
from ..schemas.localize import LocalizeRequest
from ..services import content as content_service
from ..services import search as search_service
from ..services import zhihu as zhihu_service
from ..services import zhihu_oauth
from ..services.agent.loop import run_decision_agent
from ..services.decision_assistant import run_decision_assistant
from ..services.decision_llm import DecisionLLMClient, DecisionLLMError
from ..services.localize import LocalizeOutputError, run_localize
from ..services.normalize import QueryError
from ..services.submissions import RateLimiter, SubmissionInvalid, create_submission
from ..services.zhihu_client import ZhihuClient, ZhihuError
from .deps import (
    get_agent_llm_client,
    get_clock,
    get_decision_llm_client,
    get_session,
    get_settings_dep,
    get_zhihu_client,
)
from .errors import ApiError, error_response

router = APIRouter(prefix="/api/v1")
decision_logger = logging.getLogger("app.decision_assistant")
agent_logger = logging.getLogger("app.decision_agent")
zhihu_logger = logging.getLogger("app.zhihu")


@router.get("/health")
def health(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> dict:
    try:
        session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - any DB failure means unhealthy
        return error_response(503, "SERVICE_UNAVAILABLE", "数据库暂时不可用")
    return {
        "data": {
            "status": "ok",
            # Capability flags only: health never probes an upstream service.
            "agent": {
                "enabled": settings.decision_agent_enabled,
                "llm_configured": bool(
                    settings.decision_llm_base_url and settings.decision_llm_api_key
                ),
                "state_secret_configured": bool(settings.agent_state_secret),
            },
            "zhihu": {
                "enabled": settings.zhihu_enabled,
                "content_configured": settings.zhihu_configured,
                "oauth_configured": settings.zhihu_oauth_configured,
            },
        }
    }


@router.get("/home")
def home(
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> dict:
    return {"data": content_service.home_payload(session, clock.today())}


@router.get("/catalog")
def catalog(session: Annotated[Session, Depends(get_session)]) -> dict:
    return {"data": content_service.catalog(session)}


@router.get("/entries")
def entries(
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[Clock, Depends(get_clock)],
    category: str | None = None,
    country: str | None = None,
    industry: str | None = None,
    audience: str | None = None,
    cost: Literal["free", "paid", "unknown"] | None = None,
    updated: Literal["30", "90", "all"] | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    normalised_country = (country or "").strip().upper()
    try:
        data = content_service.entries_page(
            session,
            clock,
            category=category,
            countries=[normalised_country] if normalised_country else [],
            industries=[industry] if industry else [],
            audiences=[audience] if audience else [],
            cost=cost,
            updated=updated,
            page=page,
            page_size=page_size,
        )
    except content_service.NotFound as exc:
        raise ApiError(404, "NOT_FOUND", str(exc)) from exc
    return {"data": data}


@router.get("/entries/{slug}")
def entry_detail(
    slug: str,
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> dict:
    entry = repo.get_entry(session, slug)
    if entry is None:
        raise ApiError(404, "NOT_FOUND", "条目不存在或未公开")
    return {"data": content_service.entry_detail(session, entry, clock.today())}


@router.get("/countries/{code}")
def country(
    code: str,
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> dict:
    try:
        data = content_service.country_payload(session, code, clock)
    except content_service.NotFound as exc:
        raise ApiError(404, "NOT_FOUND", str(exc)) from exc
    return {"data": data}


@router.get("/paths/{slug}")
def path_detail(
    slug: str,
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> dict:
    try:
        data = content_service.path_payload(session, slug, clock)
    except content_service.NotFound as exc:
        raise ApiError(404, "NOT_FOUND", str(exc)) from exc
    return {"data": data}


@router.get("/providers")
def providers(
    session: Annotated[Session, Depends(get_session)],
    country: str | None = None,
    service: str | None = None,
) -> dict:
    return {"data": content_service.providers_payload(session, country=country, service=service)}


@router.get("/search")
def search(
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[Clock, Depends(get_clock)],
    q: str = "",
    category: str | None = None,
    country: str | None = None,
    industry: str | None = None,
    audience: str | None = None,
    cost: Literal["free", "paid", "unknown"] | None = None,
    updated: Literal["30", "90", "all"] | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    normalised_country = (country or "").strip().upper()
    try:
        data = search_service.search(
            session,
            clock,
            q=q,
            category=category,
            countries=[normalised_country] if normalised_country else [],
            industries=[industry] if industry else [],
            audiences=[audience] if audience else [],
            cost=cost,
            updated=updated,
            page=page,
            page_size=page_size,
        )
    except QueryError as exc:
        raise ApiError(422, "VALIDATION_ERROR", str(exc), {"q": str(exc)}) from exc
    except content_service.NotFound as exc:
        raise ApiError(404, "NOT_FOUND", str(exc)) from exc
    return {"data": data}


@router.get("/sources")
def sources(
    session: Annotated[Session, Depends(get_session)],
    entry_slug: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    try:
        data = content_service.sources_page(
            session, entry_slug=entry_slug, page=page, page_size=page_size
        )
    except content_service.NotFound as exc:
        raise ApiError(404, "NOT_FOUND", str(exc)) from exc
    return {"data": data}


@router.get("/changelogs")
def changelogs(
    session: Annotated[Session, Depends(get_session)],
    entry_slug: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    try:
        data = content_service.changelogs_page(
            session, entry_slug=entry_slug, page=page, page_size=page_size
        )
    except content_service.NotFound as exc:
        raise ApiError(404, "NOT_FOUND", str(exc)) from exc
    return {"data": data}


@router.get("/stats")
def stats(session: Annotated[Session, Depends(get_session)]) -> dict:
    return {"data": content_service.stats(session)}


@router.post("/submissions", status_code=201)
def submissions(
    request: Request,
    payload: dict,
    session: Annotated[Session, Depends(get_session)],
) -> dict:
    limiter: RateLimiter = request.app.state.rate_limiter
    client_key = request.client.host if request.client else "unknown"
    if not limiter.allow(client_key):
        raise ApiError(429, "RATE_LIMITED", "提交过于频繁，请稍后再试")
    try:
        created = create_submission(session, payload)
        session.commit()
    except SubmissionInvalid as exc:
        session.rollback()
        raise ApiError(422, "VALIDATION_ERROR", "提交内容不合法", exc.fields) from exc
    return {"data": created}


@router.post("/decision-assistant")
def decision_assistant(
    request: Request,
    payload: DecisionAssistantRequest,
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[Clock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
    llm_client: Annotated[DecisionLLMClient | None, Depends(get_decision_llm_client)],
) -> dict:
    limiter: RateLimiter = request.app.state.decision_rate_limiter
    client_key = request.client.host if request.client else "unknown"
    if not limiter.allow(client_key):
        raise ApiError(429, "RATE_LIMITED", "决策请求过于频繁，请稍后再试")

    if len(payload.question) > settings.decision_question_max_chars:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "请求参数不合法",
            {"question": f"问题长度不得超过 {settings.decision_question_max_chars} 字"},
        )

    request_id = uuid4().hex
    started = time.perf_counter()
    result = run_decision_assistant(
        session=session,
        clock=clock,
        settings=settings,
        payload=payload,
        llm_client=llm_client,
        request_id=request_id,
    )
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    decision_logger.info(
        "decision_assistant request_id=%s mode=%s duration_ms=%.2f candidate_count=%d status=%s degraded_reason=%s",
        request_id,
        payload.mode,
        duration_ms,
        result.meta.candidate_count,
        result.status,
        result.degraded_reason,
    )
    return {"data": result}


@router.post("/localize")
def localize(
    request: Request,
    payload: LocalizeRequest,
    llm_client: Annotated[DecisionLLMClient | None, Depends(get_decision_llm_client)],
) -> dict:
    """AI rewrite for the content-localization tool. Texts are not logged or stored."""
    if llm_client is None:
        raise ApiError(503, "LOCALIZE_AI_DISABLED", "AI 改写尚未启用：后端未配置大模型密钥")
    limiter: RateLimiter = request.app.state.decision_rate_limiter
    client_key = request.client.host if request.client else "unknown"
    if not limiter.allow(client_key):
        raise ApiError(429, "RATE_LIMITED", "请求过于频繁，请稍后再试")
    if not payload.source and not payload.draft:
        raise ApiError(422, "VALIDATION_ERROR", "请求参数不合法", {"source": "请填写产品介绍"})
    try:
        result = run_localize(payload, llm_client)
    except (DecisionLLMError, LocalizeOutputError) as exc:
        decision_logger.warning("localize failed: %s", type(exc).__name__)
        raise ApiError(502, "LOCALIZE_AI_FAILED", "AI 改写暂时失败，请稍后再试") from None
    return {"data": result}


@router.post("/decision-agent")
def decision_agent(
    request: Request,
    payload: DecisionAgentRequest,
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[Clock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
    llm_client: Annotated[DecisionLLMClient | None, Depends(get_agent_llm_client)],
) -> dict:
    if not settings.decision_agent_enabled:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "对话模式暂未开放")
    if not settings.agent_state_secret:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "对话模式缺少状态签名密钥")

    limiter: RateLimiter = request.app.state.agent_rate_limiter
    client_key = request.client.host if request.client else "unknown"
    if not limiter.allow(client_key):
        raise ApiError(429, "RATE_LIMITED", "对话请求过于频繁，请稍后再试")

    if len(payload.message) > settings.decision_question_max_chars:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "请求参数不合法",
            {"message": f"消息长度不得超过 {settings.decision_question_max_chars} 字"},
        )
    if llm_client is None:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "未配置模型，无法进入对话模式")

    request_id = uuid4().hex
    started = time.perf_counter()
    turn = run_decision_agent(
        session=session,
        clock=clock,
        settings=settings,
        payload=payload,
        llm_client=llm_client,
        request_id=request_id,
    )
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    agent_logger.info(
        "decision_agent request_id=%s mode=%s duration_ms=%.2f steps=%d status=%s data_status=%s degraded_reason=%s",
        request_id,
        payload.mode,
        duration_ms,
        len(turn.steps),
        turn.status,
        turn.data.status,
        turn.data.degraded_reason,
    )
    return {"data": turn}


# ---------------------------------------------------------------- 知乎只读代理
# 浏览器永不直连知乎：Access Secret 只存在于后端环境变量。
# 静态站没有任何能安全存放密钥的位置，所以全部走这三个只读代理。


def _guard_zhihu(request: Request, settings: Settings, client: ZhihuClient | None) -> ZhihuClient:
    if not settings.zhihu_enabled:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "知乎功能暂未开放")
    if client is None:
        # 明确告知“未接入”，不返回空列表——空列表会被读成“知乎上没人讨论”。
        raise ApiError(503, "SERVICE_UNAVAILABLE", "未配置知乎 Access Secret，无法读取知乎内容")
    limiter: RateLimiter = request.app.state.zhihu_rate_limiter
    client_key = request.client.host if request.client else "unknown"
    if not limiter.allow(client_key):
        raise ApiError(429, "RATE_LIMITED", "知乎请求过于频繁，请稍后再试")
    return client


def _zhihu_api_error(exc: ZhihuError) -> ApiError:
    """Map platform business codes onto HTTP status codes.

    30001/30002 are budget problems, so they surface as 429 and must not be
    retried automatically: a retry burns the remaining daily quota faster.
    """
    if exc.is_rate_limited:
        return ApiError(429, "RATE_LIMITED", "知乎接口达到频率或额度上限，请稍后再试")
    if exc.is_auth_failure:
        return ApiError(502, "UPSTREAM_ERROR", "知乎接口鉴权失败，请检查 Access Secret")
    return ApiError(502, "UPSTREAM_ERROR", "知乎接口暂时不可用")


@router.get("/zhihu/hot")
def zhihu_hot(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    client: Annotated[ZhihuClient | None, Depends(get_zhihu_client)],
    limit: Annotated[int, Query(ge=1, le=30)] = 10,
) -> dict:
    active = _guard_zhihu(request, settings, client)
    try:
        data = zhihu_service.hot_list(active, limit)
    except ZhihuError as exc:
        zhihu_logger.warning("zhihu hot_list failed code=%s", exc.code)
        raise _zhihu_api_error(exc) from None
    return {"data": data}


@router.get("/zhihu/questions")
def zhihu_questions(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    client: Annotated[ZhihuClient | None, Depends(get_zhihu_client)],
    q: str = "",
    count: Annotated[int, Query(ge=1, le=10)] = 5,
) -> dict:
    """On-site free-text search (questions and articles mixed)."""
    active = _guard_zhihu(request, settings, client)
    try:
        data = zhihu_service.search_questions(active, q, count)
    except ValueError as exc:
        raise ApiError(422, "VALIDATION_ERROR", str(exc), {"q": str(exc)}) from None
    except ZhihuError as exc:
        zhihu_logger.warning("zhihu search failed code=%s", exc.code)
        raise _zhihu_api_error(exc) from None
    return {"data": data}


@router.get("/zhihu/recommend")
def zhihu_recommend(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    client: Annotated[ZhihuClient | None, Depends(get_zhihu_client)],
    q: str = "",
    count: Annotated[int, Query(ge=1, le=20)] = 5,
) -> dict:
    """Topic-based question recommendations.

    Separate from ``/zhihu/questions`` on purpose: this is the endpoint built for
    demand discovery, and it shares the smaller ``question_discovery`` quota, so
    the two must stay independently observable.
    """
    active = _guard_zhihu(request, settings, client)
    try:
        data = zhihu_service.recommend_questions(active, q, count)
    except ValueError as exc:
        raise ApiError(422, "VALIDATION_ERROR", str(exc), {"q": str(exc)}) from None
    except ZhihuError as exc:
        zhihu_logger.warning("zhihu recommend failed code=%s", exc.code)
        raise _zhihu_api_error(exc) from None
    return {"data": data}


@router.get("/zhihu/quota")
def zhihu_quota(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    client: Annotated[ZhihuClient | None, Depends(get_zhihu_client)],
) -> dict:
    """Remaining daily quota. Does not consume business quota upstream."""
    active = _guard_zhihu(request, settings, client)
    try:
        data = zhihu_service.quota(active)
    except ZhihuError as exc:
        zhihu_logger.warning("zhihu quota failed code=%s", exc.code)
        raise _zhihu_api_error(exc) from None
    return {"data": data}


@router.get("/zhihu/answers")
def zhihu_answers(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    client: Annotated[ZhihuClient | None, Depends(get_zhihu_client)],
    question_url: str = "",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> dict:
    active = _guard_zhihu(request, settings, client)
    try:
        data = zhihu_service.question_answers(active, question_url, offset, limit)
    except ValueError as exc:
        # 域名白名单之外一律拒绝，否则这个代理会变成任意 URL 的 SSRF 跳板。
        raise ApiError(
            422, "VALIDATION_ERROR", str(exc), {"question_url": str(exc)}
        ) from None
    except ZhihuError as exc:
        zhihu_logger.warning("zhihu question_answers failed code=%s", exc.code)
        raise _zhihu_api_error(exc) from None
    return {"data": data}


# ---------------------------------------------------------------- 知乎 OAuth 登录
# 回调不回传 state，无法做标准 CSRF 校验：这里用一次性 nonce cookie 做部分防护。


def _set_cookie(response: Response, name: str, value: str, max_age: int, secure: bool) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )


def _cookies_secure(settings: Settings) -> bool:
    """Only mark cookies Secure when the callback is itself HTTPS."""
    return (settings.zhihu_oauth_redirect_uri or "").lower().startswith("https://")


@router.get("/auth/zhihu/start")
def zhihu_auth_start(
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> RedirectResponse:
    if not settings.zhihu_oauth_configured:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "知乎登录暂未开放")
    assert settings.zhihu_oauth_app_id and settings.zhihu_oauth_redirect_uri
    assert settings.zhihu_session_secret

    nonce = zhihu_oauth.new_nonce()
    try:
        target = zhihu_oauth.build_authorize_url(
            authorize_url=settings.zhihu_oauth_authorize_url,
            app_id=settings.zhihu_oauth_app_id,
            redirect_uri=settings.zhihu_oauth_redirect_uri,
        )
    except zhihu_oauth.ZhihuOAuthError as exc:
        raise ApiError(503, "SERVICE_UNAVAILABLE", str(exc)) from None

    response = RedirectResponse(target, status_code=302)
    _set_cookie(
        response,
        zhihu_oauth.NONCE_COOKIE,
        zhihu_oauth.nonce_cookie_value(nonce, settings.zhihu_session_secret),
        zhihu_oauth.NONCE_TTL_SECONDS,
        _cookies_secure(settings),
    )
    return response


@router.get("/auth/zhihu/callback")
def zhihu_auth_callback(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> RedirectResponse:
    if not settings.zhihu_oauth_configured:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "知乎登录暂未开放")
    assert settings.zhihu_oauth_app_id and settings.zhihu_oauth_app_key
    assert settings.zhihu_oauth_redirect_uri and settings.zhihu_session_secret

    if not zhihu_oauth.verify_nonce_cookie(
        request.cookies.get(zhihu_oauth.NONCE_COOKIE), settings.zhihu_session_secret
    ):
        raise ApiError(400, "VALIDATION_ERROR", "授权校验失败，请重新从本站发起登录")

    code = zhihu_oauth.extract_code(dict(request.query_params))
    if code is None:
        raise ApiError(400, "VALIDATION_ERROR", "回调缺少授权码")

    try:
        token = zhihu_oauth.exchange_code(
            token_url=settings.zhihu_oauth_token_url,
            app_id=settings.zhihu_oauth_app_id,
            app_key=settings.zhihu_oauth_app_key,
            redirect_uri=settings.zhihu_oauth_redirect_uri,
            code=code,
            timeout_seconds=settings.zhihu_timeout_seconds,
        )
        profile = zhihu_oauth.fetch_profile(
            user_url=settings.zhihu_oauth_user_url,
            access_token=token,
            timeout_seconds=settings.zhihu_timeout_seconds,
        )
    except zhihu_oauth.ZhihuOAuthError as exc:
        # 只记录类别，不记录 code/token 原文。
        zhihu_logger.warning("zhihu oauth failed: %s", type(exc).__name__)
        raise ApiError(502, "UPSTREAM_ERROR", "知乎授权未能完成，请稍后重试") from None
    finally:
        # 令牌用完即弃：读完资料后不再保留，任何地方都不持久化。
        token = ""

    destination = settings.zhihu_oauth_success_redirect or "/zhihu/"
    response = RedirectResponse(destination, status_code=302)
    _set_cookie(
        response,
        zhihu_oauth.SESSION_COOKIE,
        zhihu_oauth.save_session(profile, settings.zhihu_session_secret),
        zhihu_oauth.SESSION_TTL_SECONDS,
        _cookies_secure(settings),
    )
    response.delete_cookie(zhihu_oauth.NONCE_COOKIE, path="/")
    return response


@router.get("/auth/zhihu/me")
def zhihu_auth_me(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> dict:
    profile = (
        zhihu_oauth.load_session(
            request.cookies.get(zhihu_oauth.SESSION_COOKIE), settings.zhihu_session_secret
        )
        if settings.zhihu_session_secret
        else None
    )
    return {
        "data": {
            "authenticated": profile is not None,
            "login_available": settings.zhihu_oauth_configured,
            "user": profile.public_dict() if profile else None,
        }
    }


@router.post("/auth/zhihu/logout")
def zhihu_auth_logout() -> Response:
    response = Response(status_code=204)
    response.delete_cookie(zhihu_oauth.SESSION_COOKIE, path="/")
    response.delete_cookie(zhihu_oauth.NONCE_COOKIE, path="/")
    return response
