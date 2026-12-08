"""Zhihu read-only service layer: caching, normalisation and URL validation.

The hot list is site-wide data shared by every visitor, so it is cached in
process. Without that, each page view spends one daily-quota call on identical
content. ``zhihu_search`` is keyed by query because different users ask
different things, with a shorter TTL.

Everything returned here is community content. It carries ``is_official:
false`` so no downstream consumer can mistake it for a verified official
source; see the boundary note in the agent tool.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from .zhihu_client import ZhihuClient, ZhihuError

#: Only these hosts/paths may be passed through to the answers endpoint.
#: Without this the proxy would forward arbitrary URLs upstream (SSRF).
_ALLOWED_QUESTION_HOSTS = {"www.zhihu.com", "zhihu.com", "zhuanlan.zhihu.com"}
_QUESTION_PATH_RE = re.compile(r"^/question/\d+/?$")
_ARTICLE_PATH_RE = re.compile(r"^/p/\d+/?$")

HOT_TTL_SECONDS = 12 * 3600.0
SEARCH_TTL_SECONDS = 6 * 3600.0
RECOMMEND_TTL_SECONDS = 6 * 3600.0
QUOTA_TTL_SECONDS = 60.0
_MAX_CACHE_ENTRIES = 64
_MAX_SUMMARY_CHARS = 300
_MAX_QUERY_CHARS = 80

# TTLs are deliberately long. Measured quota on a trial account (2026-12-07):
# hot_list 2/day, zhihu_search 10/day, question_discovery 10/day. A 5-minute
# TTL would spend a whole day of budget in ten minutes of ordinary browsing.
# Paired with the stale-on-error fallback below, this is what keeps the panel
# usable at all on a trial credential.

#: Collapse <em> highlight markup and any other tag the platform may emit.
_TAG_RE = re.compile(r"<[^>]{0,200}>")


class ZhihuNotConfigured(Exception):
    """Raised when no access secret is configured.

    Callers must surface this as an explicit "not connected" state. Returning
    an empty list instead would read as "nobody on Zhihu discusses this",
    which is a different and false claim.
    """


def is_allowed_question_url(url: str) -> bool:
    """Validate a Zhihu question or article URL before proxying it."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    if parts.scheme != "https" or parts.hostname not in _ALLOWED_QUESTION_HOSTS:
        return False
    if parts.username or parts.password or parts.port:
        return False
    path = parts.path or "/"
    return bool(_QUESTION_PATH_RE.match(path) or _ARTICLE_PATH_RE.match(path))


def _clean_text(value: object, limit: int = _MAX_SUMMARY_CHARS) -> str:
    if not isinstance(value, str):
        return ""
    stripped = _TAG_RE.sub("", value)
    return " ".join(stripped.split())[:limit]


def _clean_url(value: object) -> str:
    if not isinstance(value, str):
        return ""
    candidate = value.strip()
    if not candidate.lower().startswith("https://"):
        return ""
    return candidate[:600]


def _as_int(value: object) -> int | None:
    """Coerce platform numerics without letting bools or strings through silently."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


@dataclass
class _TtlCache:
    """Tiny single-process TTL cache with stale-on-error fallback.

    Matches the existing in-memory ``RateLimiter``: good enough for one free
    instance, and explicitly not a shared cache for a multi-process deploy.

    ``get(allow_stale=True)`` returns an expired entry instead of ``None``.
    With a trial quota of two hot-list calls per day, serving a slightly old
    list beats showing an error the user cannot act on.
    """

    ttl: float
    _entries: dict[str, tuple[float, Any]] = None  # type: ignore[assignment]
    _lock: threading.Lock = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        self._entries = {}
        self._lock = threading.Lock()

    def get(self, key: str, *, now: float | None = None, allow_stale: bool = False) -> Any | None:
        current = time.monotonic() if now is None else now
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            stored_at, value = entry
            if current - stored_at > self.ttl:
                if not allow_stale:
                    return None
                return value
            return value

    def set(self, key: str, value: Any, *, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        with self._lock:
            if len(self._entries) >= _MAX_CACHE_ENTRIES:
                oldest = min(self._entries, key=lambda k: self._entries[k][0])
                self._entries.pop(oldest, None)
            self._entries[key] = (current, value)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


_hot_cache = _TtlCache(HOT_TTL_SECONDS)
_search_cache = _TtlCache(SEARCH_TTL_SECONDS)
_recommend_cache = _TtlCache(RECOMMEND_TTL_SECONDS)
_quota_cache = _TtlCache(QUOTA_TTL_SECONDS)


def reset_caches() -> None:
    """Test hook: drop cached upstream payloads."""
    _hot_cache.clear()
    _search_cache.clear()
    _recommend_cache.clear()
    _quota_cache.clear()


def _normalise_hot_items(data: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    raw_items = data.get("Items") or data.get("items") or []
    items: list[dict[str, Any]] = []
    for raw in raw_items if isinstance(raw_items, list) else []:
        if not isinstance(raw, dict):
            continue
        title = _clean_text(raw.get("Title") or raw.get("title"), 200)
        url = _clean_url(raw.get("Url") or raw.get("url"))
        if not title or not url:
            continue
        items.append(
            {
                "title": title,
                "url": url,
                "summary": _clean_text(raw.get("Summary") or raw.get("summary")),
                "thumbnail_url": _clean_url(raw.get("ThumbnailUrl") or raw.get("thumbnailUrl"))
                or None,
                "is_official": False,
            }
        )
        if len(items) >= limit:
            break
    return items


def hot_list(client: ZhihuClient | None, limit: int = 10) -> dict[str, Any]:
    """Cached hot list. Raises ``ZhihuNotConfigured`` when no secret is set."""
    if client is None:
        raise ZhihuNotConfigured("Zhihu access secret is not configured")
    bounded = max(1, min(30, int(limit)))
    key = f"hot:{bounded}"
    cached = _hot_cache.get(key)
    if cached is not None:
        return {**cached, "cached": True}

    try:
        data = client.hot_list(bounded)
    except ZhihuError as exc:
        # Out of daily quota: a stale list is far more useful than an error.
        stale = _hot_cache.get(key, allow_stale=True)
        if stale is not None:
            return {**stale, "cached": True, "stale": True}
        raise exc

    payload = {
        "items": _normalise_hot_items(data, bounded),
        "source": "zhihu_hot_list",
        "is_official_source": False,
        "cached": False,
        "stale": False,
    }
    _hot_cache.set(key, payload)
    return payload


def _normalise_search_items(data: dict[str, Any], count: int) -> list[dict[str, Any]]:
    raw_items = data.get("Items") or data.get("items") or []
    items: list[dict[str, Any]] = []
    for raw in raw_items if isinstance(raw_items, list) else []:
        if not isinstance(raw, dict):
            continue
        title = _clean_text(raw.get("Title") or raw.get("title"), 200)
        url = _clean_url(raw.get("Url") or raw.get("url"))
        if not title or not url:
            continue
        vote = raw.get("VoteUpCount", raw.get("voteUpCount"))
        comment = raw.get("CommentCount", raw.get("commentCount"))
        items.append(
            {
                "title": title,
                "url": url,
                "content_type": _clean_text(raw.get("ContentType") or raw.get("contentType"), 40)
                or None,
                "excerpt": _clean_text(raw.get("ContentText") or raw.get("contentText")),
                "author_name": _clean_text(raw.get("AuthorName") or raw.get("authorName"), 60)
                or None,
                "vote_up_count": int(vote) if isinstance(vote, int) and not isinstance(vote, bool) else None,
                "comment_count": int(comment)
                if isinstance(comment, int) and not isinstance(comment, bool)
                else None,
                "is_official": False,
            }
        )
        if len(items) >= count:
            break
    return items


def search_questions(
    client: ZhihuClient | None, query: str, count: int = 5
) -> dict[str, Any]:
    """Cached on-site search: free-text discovery across questions and articles."""
    if client is None:
        raise ZhihuNotConfigured("Zhihu access secret is not configured")
    cleaned = " ".join(query.split())[:_MAX_QUERY_CHARS]
    if not cleaned:
        raise ValueError("查询关键词不能为空")
    bounded = max(1, min(10, int(count)))
    key = f"search:{bounded}:{cleaned.casefold()}"
    cached = _search_cache.get(key)
    if cached is not None:
        return {**cached, "cached": True}

    try:
        data = client.search(cleaned, bounded)
    except ZhihuError as exc:
        stale = _search_cache.get(key, allow_stale=True)
        if stale is not None:
            return {**stale, "cached": True, "stale": True}
        raise exc

    payload = {
        "query": cleaned,
        "items": _normalise_search_items(data, bounded),
        "source": "zhihu_search",
        "is_official_source": False,
        "cached": False,
        "stale": False,
    }
    _search_cache.set(key, payload)
    return payload


def recommend_questions(
    client: ZhihuClient | None, query: str, count: int = 5
) -> dict[str, Any]:
    """Topic-based question recommendations.

    This is the endpoint actually designed for "发现需求": it returns questions
    the platform considers worth answering for a topic, rather than ranking
    existing content like ``zhihu_search`` does. ``Query`` is mandatory here —
    omitting it would fall back to the credential owner's personal profile,
    which says nothing about the export business.
    """
    if client is None:
        raise ZhihuNotConfigured("Zhihu access secret is not configured")
    cleaned = " ".join(query.split())[:_MAX_QUERY_CHARS]
    if not cleaned:
        raise ValueError("主题关键词不能为空")
    bounded = max(1, min(20, int(count)))
    key = f"recommend:{bounded}:{cleaned.casefold()}"
    cached = _recommend_cache.get(key)
    if cached is not None:
        return {**cached, "cached": True}

    try:
        data = client.question_recommendations(cleaned, bounded)
    except ZhihuError as exc:
        stale = _recommend_cache.get(key, allow_stale=True)
        if stale is not None:
            return {**stale, "cached": True, "stale": True}
        raise exc

    raw_items = data.get("Items") or data.get("items") or []
    items: list[dict[str, Any]] = []
    for raw in raw_items if isinstance(raw_items, list) else []:
        if not isinstance(raw, dict):
            continue
        title = _clean_text(raw.get("Title") or raw.get("title"), 200)
        url = _clean_url(raw.get("Url") or raw.get("url"))
        if not title or not url:
            continue
        items.append({"title": title, "url": url, "is_official": False})
        if len(items) >= bounded:
            break

    payload = {
        "query": cleaned,
        "items": items,
        "source": "zhihu_question_recommendations",
        "is_official_source": False,
        "cached": False,
        "stale": False,
    }
    _recommend_cache.set(key, payload)
    return payload


def quota(client: ZhihuClient | None) -> dict[str, Any]:
    """Remaining daily quota; also the cheapest credential validity check."""
    if client is None:
        raise ZhihuNotConfigured("Zhihu access secret is not configured")
    cached = _quota_cache.get("quota")
    if cached is not None:
        return {**cached, "cached": True}

    raw = client.quota()
    groups: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        groups.append(
            {
                "api_id": _clean_text(item.get("APIID"), 40) or None,
                "name": _clean_text(item.get("APIName"), 40) or None,
                "total": _as_int(item.get("TotalQuota")),
                "used": _as_int(item.get("TotalUsed")),
                "remaining": _as_int(item.get("RemainingQuota")),
            }
        )
    payload = {"groups": groups, "cached": False}
    _quota_cache.set("quota", payload)
    return payload


def question_answers(
    client: ZhihuClient | None, question_url: str, offset: int = 0, limit: int = 20
) -> dict[str, Any]:
    """Answer summaries for one question, paging strictly by ``NextOffset``."""
    if client is None:
        raise ZhihuNotConfigured("Zhihu access secret is not configured")
    if not is_allowed_question_url(question_url):
        raise ValueError("question_url 必须是 https 的知乎问题或专栏文章链接")

    data = client.question_answers(question_url.strip(), offset=offset, limit=limit)
    raw_items = data.get("Items") or data.get("items") or []
    items = [
        {
            "summary": _clean_text(raw.get("Summary") or raw.get("summary"), 600),
            "url": _clean_url(raw.get("Url") or raw.get("url")) or None,
            # Confirmed fields: ContentType ("answer"/"article") and ContentToken.
            "content_type": _clean_text(raw.get("ContentType") or raw.get("contentType"), 40)
            or None,
            "content_token": _clean_text(
                raw.get("ContentToken") or raw.get("contentToken"), 40
            )
            or None,
            "is_official": False,
        }
        for raw in (raw_items if isinstance(raw_items, list) else [])
        if isinstance(raw, dict) and _clean_text(raw.get("Summary") or raw.get("summary"))
    ]

    raw_paging = data.get("Paging") or data.get("paging") or {}
    paging = raw_paging if isinstance(raw_paging, dict) else {}
    # NextOffset is Int64 upstream and may arrive as a numeric string.
    next_offset = _as_int(paging.get("NextOffset", paging.get("nextOffset")))
    is_end = bool(paging.get("IsEnd", paging.get("isEnd", True)))
    # No NextOffset means stop, even when IsEnd is false: a computed offset
    # would skip filtered answers.
    if next_offset is None or next_offset <= offset:
        next_offset = None
        is_end = True

    return {
        "items": items,
        "next_offset": next_offset,
        "is_end": is_end,
        "source": "zhihu_question_answers",
        "is_official_source": False,
    }


__all__ = [
    "ZhihuError",
    "ZhihuNotConfigured",
    "hot_list",
    "is_allowed_question_url",
    "question_answers",
    "quota",
    "recommend_questions",
    "reset_caches",
    "search_questions",
]
