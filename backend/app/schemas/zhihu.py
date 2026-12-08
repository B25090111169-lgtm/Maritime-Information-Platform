"""Pydantic schemas for the Zhihu integration.

``is_official`` is present on every content item and is always ``false``.
Zhihu is user-generated content: it can suggest which topics deserve a
knowledge-base entry, but it is never compliance evidence. Keeping the flag on
the wire means a frontend or agent cannot lose that distinction by accident.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ZhihuHotItem(BaseModel):
    title: str
    url: str
    summary: str = ""
    thumbnail_url: str | None = None
    is_official: bool = False


class ZhihuHotList(BaseModel):
    items: list[ZhihuHotItem] = Field(default_factory=list)
    source: str = "zhihu_hot_list"
    is_official_source: bool = False
    cached: bool = False
    #: Served from an expired cache because the daily quota ran out.
    stale: bool = False


class ZhihuSearchItem(BaseModel):
    title: str
    url: str
    content_type: str | None = None
    excerpt: str = ""
    author_name: str | None = None
    vote_up_count: int | None = None
    comment_count: int | None = None
    is_official: bool = False


class ZhihuSearchResult(BaseModel):
    query: str
    items: list[ZhihuSearchItem] = Field(default_factory=list)
    source: str = "zhihu_search"
    is_official_source: bool = False
    cached: bool = False
    stale: bool = False


class ZhihuRecommendItem(BaseModel):
    title: str
    url: str
    is_official: bool = False


class ZhihuRecommendResult(BaseModel):
    query: str
    items: list[ZhihuRecommendItem] = Field(default_factory=list)
    source: str = "zhihu_question_recommendations"
    is_official_source: bool = False
    cached: bool = False
    stale: bool = False


class ZhihuQuotaGroup(BaseModel):
    api_id: str | None = None
    name: str | None = None
    total: int | None = None
    used: int | None = None
    remaining: int | None = None


class ZhihuQuota(BaseModel):
    groups: list[ZhihuQuotaGroup] = Field(default_factory=list)
    cached: bool = False


class ZhihuAnswerItem(BaseModel):
    summary: str
    url: str | None = None
    content_type: str | None = None
    content_token: str | None = None
    is_official: bool = False


class ZhihuAnswerPage(BaseModel):
    items: list[ZhihuAnswerItem] = Field(default_factory=list)
    #: Always page with this value; never compute an offset from item counts.
    next_offset: int | None = None
    is_end: bool = True
    source: str = "zhihu_question_answers"
    is_official_source: bool = False


class ZhihuSessionUser(BaseModel):
    #: String, not int: Zhihu uids are int64 and lose precision in JSON.parse.
    uid: str
    name: str
    avatar_url: str | None = None
    expires_at: int


class ZhihuSessionState(BaseModel):
    authenticated: bool
    login_available: bool
    user: ZhihuSessionUser | None = None
