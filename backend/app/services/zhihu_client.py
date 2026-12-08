"""Zhihu open-platform HTTP client (stdlib only, no extra dependency).

Follows the existing ``decision_llm.py`` style: ``urllib.request`` only, so the
free Render instance installs nothing extra.

Auth: every data endpoint takes ``Authorization: Bearer <access_secret>`` plus
``X-Request-Timestamp`` (seconds). The timestamp is recomputed on every request
because a stale one is rejected as an auth failure.

Every endpoint and field name below was confirmed against the live platform on
2026-12-07 (see ``tests/test_zhihu.py`` for the recorded shapes):

* ``/content/hot_list``            Limit 1-30
* ``/content/zhihu_search``        Count 1-10
* ``/user/question_recommendations`` Count 1-20, ``Query`` switches profile→topic
* ``/content/question_answers``     QuestionUrl/Offset/Limit, Paging.NextOffset
* ``/quota``                        does not consume business quota

Paths stay overridable so a platform move is a config change, not a code change.
"""

from __future__ import annotations

import http.client
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

DEFAULT_BASE_URL = "https://developer.zhihu.com/api/v1"

#: Platform business codes. 0 means success.
CODE_OK = 0
CODE_BAD_PARAM = 10001
CODE_AUTH_FAILED = 20001
CODE_RATE_LIMITED = 30001
CODE_QUOTA_EXCEEDED = 30002

#: Documented per-request ceilings; requests are clamped instead of rejected.
MAX_HOT_LIMIT = 30
MAX_SEARCH_COUNT = 10
MAX_RECOMMEND_COUNT = 20
MAX_ANSWER_LIMIT = 50


class ZhihuError(Exception):
    """Upstream failure carrying the platform business code.

    ``code`` is -1 for transport-level problems that never reached the
    platform, so callers can tell "Zhihu said no" from "we could not ask".
    """

    def __init__(self, code: int, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message

    @property
    def is_rate_limited(self) -> bool:
        return self.code in (CODE_RATE_LIMITED, CODE_QUOTA_EXCEEDED)

    @property
    def is_auth_failure(self) -> bool:
        return self.code == CODE_AUTH_FAILED


@dataclass(frozen=True)
class ZhihuClient:
    access_secret: str
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = 10.0
    #: Overridable endpoint paths; defaults match the live platform.
    paths: dict[str, str] = field(
        default_factory=lambda: {
            "hot_list": "/content/hot_list",
            "search": "/content/zhihu_search",
            "recommendations": "/user/question_recommendations",
            "question_answers": "/content/question_answers",
            "quota": "/quota",
        }
    )

    def _request(self, path_key: str, query: dict[str, Any]) -> Any:
        """Perform one authenticated GET and return the raw ``Data`` payload.

        ``Data`` is an object on every content endpoint but an array on
        ``/quota``, so the envelope parser must not assume a shape.
        """
        path = self.paths.get(path_key)
        if not path:
            raise ZhihuError(-1, f"endpoint not configured: {path_key}")
        if not self.access_secret.strip():
            raise ZhihuError(CODE_AUTH_FAILED, "missing Zhihu access secret")

        url = f"{self.base_url.rstrip('/')}{path}?{urllib.parse.urlencode(query)}"
        request = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {self.access_secret}",
                # Recomputed per request: a cached timestamp fails auth.
                "X-Request-Timestamp": str(int(time.time())),
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="GET",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            try:
                exc.close()
            except Exception:  # noqa: BLE001 - closing must never mask the error
                pass
            # 429 upstream is the same budget problem as business code 30001.
            code = CODE_RATE_LIMITED if status == 429 else -1
            raise ZhihuError(code, f"upstream HTTP {status}") from None
        except (TimeoutError, socket.timeout):
            raise ZhihuError(-1, "upstream request timed out") from None
        except urllib.error.URLError as exc:
            reason = type(exc.reason).__name__ if exc.reason is not None else "URLError"
            raise ZhihuError(-1, f"upstream connection failed ({reason})") from None
        except (OSError, http.client.HTTPException) as exc:
            raise ZhihuError(-1, f"upstream transport error ({type(exc).__name__})") from None

        try:
            envelope = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ZhihuError(-1, "upstream returned invalid JSON") from None
        if not isinstance(envelope, dict):
            raise ZhihuError(-1, "upstream envelope must be a JSON object")

        code = envelope.get("Code", envelope.get("code"))
        if code is None:
            # Some gateways omit Code on success; accept a present Data payload.
            data = envelope.get("Data", envelope.get("data"))
            if data is not None:
                return data
            raise ZhihuError(-1, "upstream envelope missing Code and Data")
        try:
            code_int = int(code)
        except (TypeError, ValueError):
            raise ZhihuError(-1, "upstream Code is not an integer") from None
        if code_int != CODE_OK:
            message = str(envelope.get("Message", envelope.get("message", "")))[:200]
            raise ZhihuError(code_int, message or "upstream rejected the request")

        return envelope.get("Data", envelope.get("data"))

    def _get(self, path_key: str, query: dict[str, Any]) -> dict[str, Any]:
        """Object-typed variant used by every content endpoint."""
        data = self._request(path_key, query)
        return data if isinstance(data, dict) else {}

    def hot_list(self, limit: int = MAX_HOT_LIMIT) -> dict[str, Any]:
        """Current hot list. Returns ``Items[]`` with Title/Url/Summary/ThumbnailUrl."""
        return self._get("hot_list", {"Limit": max(1, min(MAX_HOT_LIMIT, int(limit)))})

    def search(self, query: str, count: int = 5) -> dict[str, Any]:
        """On-site search: the question/demand discovery path for a topic."""
        cleaned = query.strip()
        if not cleaned:
            raise ZhihuError(CODE_BAD_PARAM, "query must not be empty")
        return self._get(
            "search",
            {"Query": cleaned, "Count": max(1, min(MAX_SEARCH_COUNT, int(count)))},
        )

    def question_answers(
        self, question_url: str, offset: int = 0, limit: int = 20
    ) -> dict[str, Any]:
        """Answer summaries for one question.

        Paging must follow ``Paging.NextOffset`` rather than counting returned
        items: filtered answers make a page shorter than ``Limit``, sometimes
        empty, so a computed offset silently skips content.
        """
        cleaned = question_url.strip()
        if not cleaned:
            raise ZhihuError(CODE_BAD_PARAM, "question_url must not be empty")
        return self._get(
            "question_answers",
            {
                "QuestionUrl": cleaned,
                "Offset": max(0, int(offset)),
                "Limit": max(1, min(MAX_ANSWER_LIMIT, int(limit))),
            },
        )

    def question_recommendations(self, query: str | None, count: int = 5) -> dict[str, Any]:
        """Topic-based demand discovery: the purpose-built "what are people asking" call.

        Omitting ``Query`` switches the platform to profile mode (recommendations
        based on the Access Secret owner's own history), which is meaningless for
        a B2B tool — so an empty query is rejected here instead of silently
        returning the account owner's feed.
        """
        params: dict[str, Any] = {"Count": max(1, min(MAX_RECOMMEND_COUNT, int(count)))}
        if query is not None:
            cleaned = " ".join(query.split())
            if not cleaned:
                raise ZhihuError(CODE_BAD_PARAM, "query must not be blank")
            params["Query"] = cleaned
        return self._get("recommendations", params)

    def quota(self, api_ids: list[str] | None = None) -> list[dict[str, Any]]:
        """Remaining daily quota per capability group.

        This call does not consume business quota, so it is the cheapest way to
        check whether a credential is valid before spending a real call.
        ``Data`` here is an array, unlike every content endpoint.
        """
        params: dict[str, Any] = {}
        if api_ids:
            params["APIIDs"] = ",".join(str(item).strip() for item in api_ids if str(item).strip())
        data = self._request("quota", params)
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        return []
