"""HTTP layer: parsing, status codes, dependency wiring. No domain rules here."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.clock import Clock
from ..repositories import content as repo
from ..services import content as content_service
from ..services import search as search_service
from ..services.normalize import QueryError
from ..services.submissions import RateLimiter, SubmissionInvalid, create_submission
from .deps import get_clock, get_session
from .errors import ApiError, error_response

router = APIRouter(prefix="/api/v1")


@router.get("/health")
def health(
    session: Annotated[Session, Depends(get_session)],
) -> dict:
    try:
        session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - any DB failure means unhealthy
        return error_response(503, "SERVICE_UNAVAILABLE", "数据库暂时不可用")
    return {"data": {"status": "ok"}}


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
