"""Zhihu integration: client, cache, SSRF guard, OAuth session and routes.

Every upstream call is stubbed at the ``urllib`` boundary, the same technique
``test_decision_assistant_full.py`` uses for the LLM transport, so no test
touches the network or spends real quota.
"""

from __future__ import annotations

import io
import json
import time
import urllib.error
import urllib.request
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core.clock import FixedClock
from app.core.config import Settings
from app.main import create_app
from app.services import zhihu as zhihu_service
from app.services import zhihu_oauth
from app.services.zhihu_client import (
    CODE_AUTH_FAILED,
    CODE_RATE_LIMITED,
    ZhihuClient,
    ZhihuError,
)

CLOCK = FixedClock(date(2026, 11, 30))
SECRET = "unit-test-session-secret"


@pytest.fixture(autouse=True)
def _clear_zhihu_caches():
    zhihu_service.reset_caches()
    yield
    zhihu_service.reset_caches()


def _envelope(code: int = 0, data: dict[str, Any] | None = None, message: str = "") -> bytes:
    return json.dumps(
        {"Code": code, "Message": message, "Data": data or {}}, ensure_ascii=False
    ).encode()


class _FakeResponse(io.BytesIO):
    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def _stub_urlopen(monkeypatch: pytest.MonkeyPatch, handler) -> list[dict[str, Any]]:
    """Capture every outbound request and return scripted bytes."""
    calls: list[dict[str, Any]] = []

    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        record = {
            "url": request.full_url,
            "headers": dict(request.headers),
            "method": request.get_method(),
            "body": request.data.decode() if request.data else None,
            "timeout": timeout,
        }
        calls.append(record)
        result = handler(record)
        if isinstance(result, BaseException):
            raise result
        return _FakeResponse(result)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return calls


# --------------------------------------------------------------- client


def test_client_sends_bearer_and_fresh_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _stub_urlopen(
        monkeypatch, lambda _r: _envelope(data={"Items": [], "Total": 0})
    )
    client = ZhihuClient(access_secret="zh-secret", timeout_seconds=7.5)

    before = int(time.time())
    client.hot_list(10)
    after = int(time.time())

    assert len(calls) == 1
    headers = {k.lower(): v for k, v in calls[0]["headers"].items()}
    assert headers["authorization"] == "Bearer zh-secret"
    # Recomputed per request: a stale timestamp is rejected as an auth failure.
    assert before <= int(headers["x-request-timestamp"]) <= after
    assert "Limit=10" in calls[0]["url"]
    assert calls[0]["timeout"] == 7.5


def test_client_clamps_out_of_range_parameters(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _stub_urlopen(monkeypatch, lambda _r: _envelope(data={"Items": []}))
    client = ZhihuClient(access_secret="zh-secret")

    client.hot_list(999)
    client.search("非洲 建材", count=99)
    client.question_answers("https://www.zhihu.com/question/1", offset=-5, limit=500)

    assert "Limit=30" in calls[0]["url"]
    assert "Count=10" in calls[1]["url"]
    assert "Offset=0" in calls[2]["url"] and "Limit=50" in calls[2]["url"]


def test_client_maps_business_codes_to_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_urlopen(monkeypatch, lambda _r: _envelope(code=CODE_RATE_LIMITED, message="too fast"))
    with pytest.raises(ZhihuError) as rate_limited:
        ZhihuClient(access_secret="s").hot_list()
    assert rate_limited.value.is_rate_limited and not rate_limited.value.is_auth_failure

    _stub_urlopen(monkeypatch, lambda _r: _envelope(code=CODE_AUTH_FAILED))
    with pytest.raises(ZhihuError) as auth_failed:
        ZhihuClient(access_secret="s").hot_list()
    assert auth_failed.value.is_auth_failure


def test_client_maps_http_429_and_transport_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    def http_429(_record):
        return urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)  # type: ignore[arg-type]

    _stub_urlopen(monkeypatch, http_429)
    with pytest.raises(ZhihuError) as exc:
        ZhihuClient(access_secret="s").hot_list()
    assert exc.value.is_rate_limited  # upstream 429 == the same budget problem

    _stub_urlopen(monkeypatch, lambda _r: TimeoutError("timed out"))
    with pytest.raises(ZhihuError) as timeout:
        ZhihuClient(access_secret="s").hot_list()
    assert timeout.value.code == -1  # never reached the platform

    _stub_urlopen(monkeypatch, lambda _r: b"not json")
    with pytest.raises(ZhihuError):
        ZhihuClient(access_secret="s").hot_list()


def test_client_requires_a_secret_and_rejects_empty_query() -> None:
    with pytest.raises(ZhihuError) as missing:
        ZhihuClient(access_secret="   ").hot_list()
    assert missing.value.is_auth_failure

    with pytest.raises(ZhihuError):
        ZhihuClient(access_secret="s").search("   ")


# --------------------------------------------------------------- service layer


def test_hot_list_is_cached_and_strips_markup(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "Total": 2,
        "Items": [
            {
                "Title": "非洲建材清关怎么做？",
                "Url": "https://www.zhihu.com/question/1",
                "Summary": "<em>PVoC</em> 要在装运前办",
                "ThumbnailUrl": "https://pic1.zhimg.com/a.jpg",
            },
            {"Title": "没有链接的条目", "Url": ""},  # dropped: unusable
        ],
    }
    calls = _stub_urlopen(monkeypatch, lambda _r: _envelope(data=payload))
    client = ZhihuClient(access_secret="s")

    first = zhihu_service.hot_list(client, 10)
    assert first["cached"] is False
    assert len(first["items"]) == 1
    assert first["items"][0]["summary"] == "PVoC 要在装运前办"  # highlight tags removed
    assert first["items"][0]["is_official"] is False
    assert first["is_official_source"] is False

    second = zhihu_service.hot_list(client, 10)
    assert second["cached"] is True
    # Site-wide data: a second visitor must not spend another quota call.
    assert len(calls) == 1


def test_search_cache_is_keyed_by_query(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(
            data={"Items": [{"Title": "T", "Url": "https://www.zhihu.com/question/9"}]}
        ),
    )
    client = ZhihuClient(access_secret="s")

    zhihu_service.search_questions(client, "肯尼亚 PVoC", 5)
    zhihu_service.search_questions(client, "肯尼亚 PVoC", 5)
    assert len(calls) == 1
    zhihu_service.search_questions(client, "尼日利亚 SONCAP", 5)
    assert len(calls) == 2


def test_missing_configuration_raises_instead_of_returning_empty() -> None:
    # An empty list would read as "nobody discusses this"; that is a false claim.
    with pytest.raises(zhihu_service.ZhihuNotConfigured):
        zhihu_service.hot_list(None, 10)
    with pytest.raises(zhihu_service.ZhihuNotConfigured):
        zhihu_service.search_questions(None, "x", 5)
    with pytest.raises(zhihu_service.ZhihuNotConfigured):
        zhihu_service.question_answers(None, "https://www.zhihu.com/question/1")


@pytest.mark.parametrize(
    "url",
    [
        "https://www.zhihu.com/question/123",
        "https://zhihu.com/question/123/",
        "https://zhuanlan.zhihu.com/p/456",
    ],
)
def test_allowed_question_urls(url: str) -> None:
    assert zhihu_service.is_allowed_question_url(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "http://www.zhihu.com/question/123",  # not https
        "https://evil.example.com/question/123",  # wrong host
        "https://www.zhihu.com.evil.com/question/1",  # suffix trick
        "https://www.zhihu.com/people/someone",  # wrong path
        "https://user:pw@www.zhihu.com/question/1",  # credentials
        "https://127.0.0.1/question/1",  # SSRF target
        "file:///etc/passwd",
        "",
    ],
)
def test_rejected_question_urls(url: str) -> None:
    assert zhihu_service.is_allowed_question_url(url) is False


def test_question_answers_pages_by_next_offset(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(
            data={
                "Items": [
                    {"Summary": "要先出 CoC", "Url": "https://www.zhihu.com/answer/1"},
                    {"Summary": "   "},  # dropped: empty after cleaning
                ],
                "Paging": {"IsEnd": False, "NextOffset": 20, "Totals": 50},
            }
        ),
    )
    page = zhihu_service.question_answers(
        ZhihuClient(access_secret="s"), "https://www.zhihu.com/question/1"
    )
    assert len(page["items"]) == 1
    assert page["next_offset"] == 20 and page["is_end"] is False


def test_question_answers_stops_when_next_offset_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # IsEnd=false without NextOffset must stop: a computed offset would skip
    # filtered answers.
    _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(
            data={"Items": [{"Summary": "x"}], "Paging": {"IsEnd": False}}
        ),
    )
    page = zhihu_service.question_answers(
        ZhihuClient(access_secret="s"), "https://www.zhihu.com/question/1"
    )
    assert page["next_offset"] is None and page["is_end"] is True


def test_question_answers_rejects_disallowed_url() -> None:
    with pytest.raises(ValueError):
        zhihu_service.question_answers(
            ZhihuClient(access_secret="s"), "https://evil.example.com/question/1"
        )


# --------------------------------------------------------------- OAuth


def test_authorize_url_contains_app_id_and_exact_redirect() -> None:
    url = zhihu_oauth.build_authorize_url(
        authorize_url="https://openapi.zhihu.com/authorize",
        app_id="app-123",
        redirect_uri="https://api.example.com/api/v1/auth/zhihu/callback",
    )
    assert url.startswith("https://openapi.zhihu.com/authorize?")
    assert "app_id=app-123" in url
    assert "response_type=code" in url
    assert "redirect_uri=https%3A%2F%2Fapi.example.com" in url

    with pytest.raises(zhihu_oauth.ZhihuOAuthError):
        zhihu_oauth.build_authorize_url(
            authorize_url="https://x", app_id="", redirect_uri="https://y"
        )


def test_callback_accepts_authorization_code_and_plain_code() -> None:
    # Observed callbacks use authorization_code; code is kept as a fallback.
    assert zhihu_oauth.extract_code({"authorization_code": "abc"}) == "abc"
    assert zhihu_oauth.extract_code({"code": "def"}) == "def"
    assert zhihu_oauth.extract_code({"authorization_code": "a", "code": "b"}) == "a"
    assert zhihu_oauth.extract_code({"state": "x"}) is None
    assert zhihu_oauth.extract_code({"code": "   "}) is None


def test_nonce_cookie_round_trip_tamper_and_expiry() -> None:
    cookie = zhihu_oauth.nonce_cookie_value(zhihu_oauth.new_nonce(), SECRET)
    assert zhihu_oauth.verify_nonce_cookie(cookie, SECRET) is True
    assert zhihu_oauth.verify_nonce_cookie(cookie + "x", SECRET) is False
    assert zhihu_oauth.verify_nonce_cookie(cookie, "other-secret") is False
    assert zhihu_oauth.verify_nonce_cookie(None, SECRET) is False
    expired_at = int(time.time()) + zhihu_oauth.NONCE_TTL_SECONDS + 10
    assert zhihu_oauth.verify_nonce_cookie(cookie, SECRET, now=expired_at) is False


def test_int64_uid_becomes_a_string(monkeypatch: pytest.MonkeyPatch) -> None:
    big_uid = 969570047710216200  # exceeds JS Number.MAX_SAFE_INTEGER
    _stub_urlopen(
        monkeypatch,
        lambda _r: json.dumps(
            {"uid": big_uid, "fullname": "测试用户", "avatar_path": "https://pic.zhimg.com/a.jpg"}
        ).encode(),
    )
    profile = zhihu_oauth.fetch_profile(
        user_url="https://openapi.zhihu.com/user", access_token="tok"
    )
    assert profile.uid == "969570047710216200"
    assert isinstance(profile.uid, str)
    # Round-tripping through JSON must not lose a digit.
    assert json.loads(json.dumps(profile.public_dict()))["uid"] == str(big_uid)


def test_exchange_code_posts_form_and_requires_token(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _stub_urlopen(
        monkeypatch, lambda _r: json.dumps({"access_token": "tok", "expires_in": 3600}).encode()
    )
    token = zhihu_oauth.exchange_code(
        token_url="https://openapi.zhihu.com/access_token",
        app_id="a",
        app_key="k",
        redirect_uri="https://api.example.com/cb",
        code="c",
    )
    assert token == "tok"
    assert calls[0]["method"] == "POST"
    body = calls[0]["body"] or ""
    assert "grant_type=authorization_code" in body and "app_key=k" in body

    _stub_urlopen(monkeypatch, lambda _r: json.dumps({"error": "bad"}).encode())
    with pytest.raises(zhihu_oauth.ZhihuOAuthError):
        zhihu_oauth.exchange_code(
            token_url="https://x", app_id="a", app_key="k", redirect_uri="https://y", code="c"
        )


def test_session_cookie_round_trip_tamper_and_expiry() -> None:
    profile = zhihu_oauth.ZhihuProfile(
        uid="969570047710216200",
        name="测试用户",
        avatar_url="https://pic.zhimg.com/a.jpg",
        expires_at=int(time.time()) + 3600,
    )
    cookie = zhihu_oauth.save_session(profile, SECRET)
    restored = zhihu_oauth.load_session(cookie, SECRET)
    assert restored is not None and restored.uid == profile.uid

    assert zhihu_oauth.load_session(cookie[:-1] + "x", SECRET) is None
    assert zhihu_oauth.load_session(cookie, "other") is None
    assert zhihu_oauth.load_session(cookie, SECRET, now=profile.expires_at + 1) is None
    assert zhihu_oauth.load_session(None, SECRET) is None


def test_access_token_never_appears_in_the_session_cookie(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_urlopen(
        monkeypatch, lambda _r: json.dumps({"uid": 7, "fullname": "U"}).encode()
    )
    profile = zhihu_oauth.fetch_profile(
        user_url="https://openapi.zhihu.com/user", access_token="super-secret-token"
    )
    cookie = zhihu_oauth.save_session(profile, SECRET)
    assert "super-secret-token" not in cookie
    assert "super-secret-token" not in json.dumps(profile.public_dict())

# --------------------------------------------------------------- 新增接口（2026-12-07 真实核对后补充）


def test_recommend_questions_returns_title_and_url_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(
            data={
                "Items": [
                    {"Title": "外贸出口非洲好做吗？", "Url": "https://www.zhihu.com/question/1"},
                    {"Title": "没有链接", "Url": ""},  # dropped
                ]
            }
        ),
    )
    result = zhihu_service.recommend_questions(ZhihuClient(access_secret="s"), "非洲 建材", 5)

    assert len(result["items"]) == 1
    assert result["items"][0]["title"] == "外贸出口非洲好做吗？"
    assert result["items"][0]["is_official"] is False
    assert "/user/question_recommendations" in calls[0]["url"]
    assert "Query=" in calls[0]["url"] and "Count=5" in calls[0]["url"]


def test_recommend_requires_a_topic_and_never_falls_back_to_profile_mode() -> None:
    # Omitting Query upstream switches to the credential owner's personal feed,
    # which says nothing about the export business: reject instead.
    with pytest.raises(ValueError):
        zhihu_service.recommend_questions(ZhihuClient(access_secret="s"), "   ", 5)
    with pytest.raises(zhihu_service.ZhihuNotConfigured):
        zhihu_service.recommend_questions(None, "非洲", 5)


def test_recommend_clamps_count_to_platform_max(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _stub_urlopen(monkeypatch, lambda _r: _envelope(data={"Items": []}))
    zhihu_service.recommend_questions(ZhihuClient(access_secret="s"), "非洲", 999)
    assert "Count=20" in calls[0]["url"]  # documented ceiling is 20


def test_quota_parses_groups_and_caches(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(
            data=[
                {
                    "APIID": "hot_list",
                    "APIName": "热榜",
                    "TotalQuota": 2,
                    "TotalUsed": 1,
                    "RemainingQuota": 1,
                },
                {"APIID": "zhihu_search", "APIName": "知乎搜索", "TotalQuota": 10},
            ]
        ),
    )
    client = ZhihuClient(access_secret="s")

    first = zhihu_service.quota(client)
    assert first["groups"][0] == {
        "api_id": "hot_list",
        "name": "热榜",
        "total": 2,
        "used": 1,
        "remaining": 1,
    }
    # Missing fields must stay None, not be invented as 0.
    assert first["groups"][1]["remaining"] is None

    second = zhihu_service.quota(client)
    assert second["cached"] is True
    assert len(calls) == 1


def test_hot_list_serves_stale_cache_when_quota_runs_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A trial account gets 2 hot-list calls per day; a stale list beats an error."""
    payload = {"Items": [{"Title": "T", "Url": "https://www.zhihu.com/question/1"}]}
    _stub_urlopen(monkeypatch, lambda _r: _envelope(data=payload))
    client = ZhihuClient(access_secret="s")
    first = zhihu_service.hot_list(client, 5)
    assert first["stale"] is False

    # Expire the entry, then make the upstream refuse.
    zhihu_service._hot_cache._entries[f"hot:5"] = (-10**9, first)  # type: ignore[attr-defined]
    _stub_urlopen(monkeypatch, lambda _r: _envelope(code=CODE_RATE_LIMITED))
    stale = zhihu_service.hot_list(client, 5)

    assert stale["cached"] is True and stale["stale"] is True
    assert len(stale["items"]) == 1


def test_hot_list_raises_when_quota_is_exhausted_with_no_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_urlopen(monkeypatch, lambda _r: _envelope(code=CODE_RATE_LIMITED))
    with pytest.raises(ZhihuError) as exc:
        zhihu_service.hot_list(ZhihuClient(access_secret="s"), 5)
    assert exc.value.is_rate_limited


def test_search_serves_stale_cache_on_upstream_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(data={"Items": [{"Title": "T", "Url": "https://www.zhihu.com/question/2"}]}),
    )
    client = ZhihuClient(access_secret="s")
    zhihu_service.search_questions(client, "非洲", 5)
    key = "search:5:非洲"
    zhihu_service._search_cache._entries[key] = (-10**9, zhihu_service._search_cache._entries[key][1])  # type: ignore[attr-defined]

    _stub_urlopen(monkeypatch, lambda _r: _envelope(code=CODE_RATE_LIMITED))
    stale = zhihu_service.search_questions(client, "非洲", 5)
    assert stale["stale"] is True and len(stale["items"]) == 1


def test_question_answers_carries_content_type_and_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(
            data={
                "Items": [
                    {
                        "ContentType": "answer",
                        "ContentToken": "1984934035852636370",
                        "Url": "https://www.zhihu.com/question/1/answer/1984934035852636370",
                        "Summary": "机会是真的，但坑也很具体。",
                    }
                ],
                "Paging": {"IsEnd": False, "NextOffset": 3},
            }
        ),
    )
    page = zhihu_service.question_answers(
        ZhihuClient(access_secret="s"), "https://www.zhihu.com/question/1"
    )
    assert page["items"][0]["content_type"] == "answer"
    assert page["items"][0]["content_token"] == "1984934035852636370"
    assert page["next_offset"] == 3


def test_next_offset_as_numeric_string_is_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # NextOffset is Int64 upstream and may arrive quoted.
    _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(
            data={"Items": [{"Summary": "x"}], "Paging": {"IsEnd": False, "NextOffset": "20"}}
        ),
    )
    page = zhihu_service.question_answers(
        ZhihuClient(access_secret="s"), "https://www.zhihu.com/question/1"
    )
    assert page["next_offset"] == 20


def test_next_offset_that_does_not_advance_stops_paging(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A non-advancing cursor would loop forever.
    _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(
            data={"Items": [{"Summary": "x"}], "Paging": {"IsEnd": False, "NextOffset": 0}}
        ),
    )
    page = zhihu_service.question_answers(
        ZhihuClient(access_secret="s"), "https://www.zhihu.com/question/1", offset=0
    )
    assert page["next_offset"] is None and page["is_end"] is True


# --------------------------------------------------------------- /user 响应语义


def test_user_profile_accepts_documented_code_20000(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The OAuth endpoints report success as code 20000, not 0.
    _stub_urlopen(
        monkeypatch,
        lambda _r: json.dumps(
            {"code": 20000, "uid": 969570047710216200, "fullname": "测试用户"}
        ).encode(),
    )
    profile = zhihu_oauth.fetch_profile(
        user_url="https://openapi.zhihu.com/user", access_token="t"
    )
    assert profile.uid == "969570047710216200"
    assert profile.name == "测试用户"


def test_user_profile_rejects_string_data_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Documented failure shape: HTTP 200 with {"code": 404, "data": "User don't exist"}.
    _stub_urlopen(
        monkeypatch,
        lambda _r: json.dumps({"code": 404, "data": "User don't exist"}).encode(),
    )
    with pytest.raises(zhihu_oauth.ZhihuOAuthError):
        zhihu_oauth.fetch_profile(user_url="https://openapi.zhihu.com/user", access_token="t")


def test_user_profile_reads_nested_data_object(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_urlopen(
        monkeypatch,
        lambda _r: json.dumps(
            {"code": 0, "data": {"uid": 5, "fullname": "嵌套用户", "avatar_path": "https://a/b.jpg"}}
        ).encode(),
    )
    profile = zhihu_oauth.fetch_profile(
        user_url="https://openapi.zhihu.com/user", access_token="t"
    )
    assert profile.uid == "5"
    assert profile.name == "嵌套用户"
    assert profile.avatar_url == "https://a/b.jpg"


def test_user_profile_without_identifier_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_urlopen(monkeypatch, lambda _r: json.dumps({"fullname": "无 id"}).encode())
    with pytest.raises(zhihu_oauth.ZhihuOAuthError):
        zhihu_oauth.fetch_profile(user_url="https://openapi.zhihu.com/user", access_token="t")


# --------------------------------------------------------------- routes


def _settings(db_url: str, **overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "database_url": db_url,
        "zhihu_enabled": True,
        "zhihu_access_secret": "zh-secret",
    }
    base.update(overrides)
    return Settings(**base)


@pytest.fixture()
def zhihu_app(engine):
    application = create_app()
    application.dependency_overrides[deps.get_clock] = lambda: CLOCK
    return application


def test_routes_return_503_when_disabled_or_unconfigured(zhihu_app, db_url: str) -> None:
    with TestClient(zhihu_app) as client:
        zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: Settings(
            database_url=db_url
        )
        res = client.get("/api/v1/zhihu/hot")
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "SERVICE_UNAVAILABLE"

        # Enabled but no secret: still an explicit 503, never an empty list.
        zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: Settings(
            database_url=db_url, zhihu_enabled=True
        )
        res = client.get("/api/v1/zhihu/hot")
        assert res.status_code == 503
        assert "data" not in res.json()


def test_hot_route_returns_items_and_caches(
    zhihu_app, db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: _settings(db_url)
    calls = _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(
            data={
                "Items": [
                    {
                        "Title": "建材出口非洲要注意什么？",
                        "Url": "https://www.zhihu.com/question/1",
                        "Summary": "装运前认证",
                    }
                ]
            }
        ),
    )
    with TestClient(zhihu_app) as client:
        first = client.get("/api/v1/zhihu/hot?limit=5")
        assert first.status_code == 200, first.text
        data = first.json()["data"]
        assert data["items"][0]["title"] == "建材出口非洲要注意什么？"
        assert data["is_official_source"] is False
        assert data["items"][0]["is_official"] is False

        second = client.get("/api/v1/zhihu/hot?limit=5")
        assert second.json()["data"]["cached"] is True
        assert len(calls) == 1


def test_questions_route_validates_and_maps_upstream_errors(
    zhihu_app, db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: _settings(db_url)
    with TestClient(zhihu_app) as client:
        empty = client.get("/api/v1/zhihu/questions?q=")
        assert empty.status_code == 422
        assert empty.json()["error"]["code"] == "VALIDATION_ERROR"

        _stub_urlopen(monkeypatch, lambda _r: _envelope(code=CODE_RATE_LIMITED))
        limited = client.get("/api/v1/zhihu/questions?q=肯尼亚 PVoC")
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "RATE_LIMITED"

        zhihu_service.reset_caches()
        _stub_urlopen(monkeypatch, lambda _r: _envelope(code=CODE_AUTH_FAILED))
        auth = client.get("/api/v1/zhihu/questions?q=尼日利亚 SONCAP")
        assert auth.status_code == 502
        assert auth.json()["error"]["code"] == "UPSTREAM_ERROR"


def test_answers_route_rejects_non_zhihu_url(zhihu_app, db_url: str) -> None:
    zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: _settings(db_url)
    with TestClient(zhihu_app) as client:
        res = client.get("/api/v1/zhihu/answers?question_url=https://evil.example.com/question/1")
        assert res.status_code == 422  # SSRF guard
        assert "question_url" in res.json()["error"]["fields"]


def test_zhihu_route_has_its_own_rate_limit(
    zhihu_app, db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.submissions import RateLimiter

    zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: _settings(db_url)
    # The limiter is built in create_app() from process settings, so the test
    # swaps the bucket itself instead of pretending an override reaches it.
    zhihu_app.state.zhihu_rate_limiter = RateLimiter(2, 60)
    _stub_urlopen(monkeypatch, lambda _r: _envelope(data={"Items": []}))
    with TestClient(zhihu_app) as client:
        statuses = [
            client.get(f"/api/v1/zhihu/questions?q=q{index}").status_code for index in range(3)
        ]
    assert statuses[:2] == [200, 200]
    assert statuses[2] == 429  # own bucket, independent of the decision limiter


def test_login_routes_require_full_oauth_configuration(zhihu_app, db_url: str) -> None:
    zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: _settings(db_url)
    with TestClient(zhihu_app) as client:
        assert client.get("/api/v1/auth/zhihu/start", follow_redirects=False).status_code == 503

        me = client.get("/api/v1/auth/zhihu/me")
        assert me.status_code == 200
        assert me.json()["data"] == {
            "authenticated": False,
            "login_available": False,
            "user": None,
        }


def _oauth_settings(db_url: str, *, redirect_scheme: str = "https") -> Settings:
    """OAuth settings for the route tests.

    ``redirect_scheme`` matters: cookies are marked ``Secure`` only when the
    callback is HTTPS, and ``TestClient`` speaks plain HTTP, so it discards a
    Secure cookie. Flow tests therefore use the http redirect (the real
    local-development configuration) while a dedicated test asserts that an
    https callback does set ``Secure``.
    """
    host = "https://api.example.com" if redirect_scheme == "https" else "http://127.0.0.1:8000"
    return _settings(
        db_url,
        zhihu_oauth_enabled=True,
        zhihu_oauth_app_id="app-123",
        zhihu_oauth_app_key="app-key",
        zhihu_oauth_redirect_uri=f"{host}/api/v1/auth/zhihu/callback",
        zhihu_oauth_success_redirect="https://site.example.com/zhihu/?login=ok",
        zhihu_session_secret=SECRET,
    )


def test_start_redirects_and_sets_httponly_nonce_cookie(zhihu_app, db_url: str) -> None:
    zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: _oauth_settings(db_url)
    with TestClient(zhihu_app) as client:
        res = client.get("/api/v1/auth/zhihu/start", follow_redirects=False)
        assert res.status_code == 302
        assert res.headers["location"].startswith("https://openapi.zhihu.com/authorize?")
        assert "app_id=app-123" in res.headers["location"]
        set_cookie = res.headers["set-cookie"]
        assert zhihu_oauth.NONCE_COOKIE in set_cookie
        assert "HttpOnly" in set_cookie and "Secure" in set_cookie


def test_callback_rejects_tampered_or_missing_nonce(zhihu_app, db_url: str) -> None:
    zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: _oauth_settings(db_url)
    with TestClient(zhihu_app) as client:
        without = client.get(
            "/api/v1/auth/zhihu/callback?authorization_code=abc", follow_redirects=False
        )
        assert without.status_code == 400

        client.cookies.set(zhihu_oauth.NONCE_COOKIE, "tampered.value")
        tampered = client.get(
            "/api/v1/auth/zhihu/callback?authorization_code=abc", follow_redirects=False
        )
        assert tampered.status_code == 400


def test_full_login_flow_sets_session_and_me_reports_user(
    zhihu_app, db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: _oauth_settings(
        db_url, redirect_scheme="http"
    )

    def handler(record: dict[str, Any]):
        if "access_token" in record["url"]:
            return json.dumps({"access_token": "tok-xyz", "expires_in": 3600}).encode()
        return json.dumps(
            {
                "uid": 969570047710216200,
                "fullname": "测试用户",
                "avatar_path": "https://pic1.zhimg.com/a.jpg",
            }
        ).encode()

    _stub_urlopen(monkeypatch, handler)

    with TestClient(zhihu_app) as client:
        started = client.get("/api/v1/auth/zhihu/start", follow_redirects=False)
        assert started.status_code == 302

        callback = client.get(
            "/api/v1/auth/zhihu/callback?authorization_code=abc", follow_redirects=False
        )
        assert callback.status_code == 302
        assert callback.headers["location"] == "https://site.example.com/zhihu/?login=ok"
        session_cookie = callback.headers["set-cookie"]
        assert zhihu_oauth.SESSION_COOKIE in session_cookie
        assert "HttpOnly" in session_cookie
        # The upstream token must not survive anywhere the browser can see.
        assert "tok-xyz" not in session_cookie

        me = client.get("/api/v1/auth/zhihu/me").json()["data"]
        assert me["authenticated"] is True
        assert me["login_available"] is True
        assert me["user"]["uid"] == "969570047710216200"  # string, not int
        assert me["user"]["name"] == "测试用户"

        assert client.post("/api/v1/auth/zhihu/logout").status_code == 204
        after = client.get("/api/v1/auth/zhihu/me").json()["data"]
        assert after["authenticated"] is False


def test_callback_upstream_failure_does_not_leak_the_code(
    zhihu_app, db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: _oauth_settings(
        db_url, redirect_scheme="http"
    )
    _stub_urlopen(monkeypatch, lambda _r: TimeoutError("timed out"))

    with TestClient(zhihu_app) as client:
        client.get("/api/v1/auth/zhihu/start", follow_redirects=False)
        res = client.get(
            "/api/v1/auth/zhihu/callback?authorization_code=secret-code", follow_redirects=False
        )
        assert res.status_code == 502
        assert "secret-code" not in res.text
        assert "app-key" not in res.text


def test_health_reports_zhihu_capability_flags(zhihu_app, db_url: str) -> None:
    zhihu_app.dependency_overrides[deps.get_settings_dep] = lambda: _oauth_settings(db_url)
    with TestClient(zhihu_app) as client:
        data = client.get("/api/v1/health").json()["data"]
    assert data["zhihu"] == {
        "enabled": True,
        "content_configured": True,
        "oauth_configured": True,
    }


# --------------------------------------------------------------- agent boundary


def test_agent_tool_never_writes_zhihu_content_into_the_ledger(
    seeded: None, session, db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The hard boundary: community content must not become citable evidence."""
    from app.schemas.decision_assistant import DecisionConditionsInput
    from app.services.agent.ledger import Ledger
    from app.services.agent.tools import TOOL_DESCRIPTIONS, zhihu_demand
    from app.services.decision_extraction import extract_context

    settings = _settings(db_url)
    extraction = extract_context(
        session, "肯尼亚建材 PVoC", DecisionConditionsInput(destination_country="KE")
    )
    ledger = Ledger()
    _stub_urlopen(
        monkeypatch,
        lambda _r: _envelope(
            data={
                "Items": [
                    {"Title": "肯尼亚清关要多久？", "Url": "https://www.zhihu.com/question/5"}
                ]
            }
        ),
    )

    result = zhihu_demand(session, CLOCK, settings, ledger, extraction, {"query": "肯尼亚 清关"})

    assert result.added == 0
    assert ledger.details == {}  # nothing citable entered the ledger
    assert ledger.refs() == []
    assert "不得作为合规依据" in result.content
    assert "不得引用" in TOOL_DESCRIPTIONS["zhihu_demand"]


def test_agent_tool_degrades_quietly_when_zhihu_is_off(
    seeded: None, session, db_url: str
) -> None:
    from app.schemas.decision_assistant import DecisionConditionsInput
    from app.services.agent.ledger import Ledger
    from app.services.agent.tools import zhihu_demand
    from app.services.decision_extraction import extract_context

    extraction = extract_context(
        session, "肯尼亚建材", DecisionConditionsInput(destination_country="KE")
    )
    result = zhihu_demand(
        session, CLOCK, Settings(database_url=db_url), Ledger(), extraction, {}
    )
    assert result.added == 0
    assert "未配置" in result.content
