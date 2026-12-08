"""Agent tools: the only way candidates can enter the ledger.

v1 ships exactly two tools, because together they already cover every
candidate source the single-shot pipeline had:

* ``search_entries`` — country-scoped retrieval, identical to Stage 2.
* ``get_entry`` — one published entry by slug, for drilling into scope/body.

Deliberately *not* tools:

* checklists and comparison tables — produced by the finalize prompt, which is
  the code path Stage 5 validates; a tool would bypass that validation;
* ports and transit countries — handled by ``extract_context``'s rule tables;
* ``country_controls.json`` — only read at build time by ``static_extras.py``,
  it is not available to the running backend.

Tool output is text written for the planner: short, grounded, and free of any
judgement. Unknown values stay "官方来源未说明" instead of being guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from sqlalchemy.orm import Session

from ...core.clock import Clock
from ...core.config import Settings
from ...repositories import content as repo
from .. import content as content_service
from ..decision_extraction import ExtractedContext
from ..decision_retrieval import (
    VerifiedCandidate,
    parse_unverified_sources,
    retrieve_for_country,
)
from .ledger import Ledger

_ISO2_RE = re.compile(r"^[A-Z]{2}$")
_MAX_PROBES = 6
_MAX_PROBE_CHARS = 60
_MAX_SLUG_CHARS = 120
_BODY_EXCERPT_CHARS = 1500
_SCOPE_EXCERPT_CHARS = 60


@dataclass(frozen=True)
class ToolResult:
    content: str  # trimmed text handed back to the planner
    added: int  # entries newly absorbed into the ledger
    total: int  # ledger size after this call


def _clean_probes(raw: object, extraction: ExtractedContext) -> list[str]:
    probes: list[str] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, str):
                continue
            text = item.strip()[:_MAX_PROBE_CHARS]
            if text and text not in probes:
                probes.append(text)
    if not probes:
        # No usable probes: fall back to the deterministic Stage 1 probes so the
        # tool still behaves like the single-shot pipeline instead of returning
        # an arbitrary slice of the country.
        probes = list(extraction.topic_probes)
    return probes[:_MAX_PROBES]


def _format_candidate_line(cand: VerifiedCandidate) -> str:
    detail = cand.detail
    scope = " ".join((detail.scope or "").split())[:_SCOPE_EXCERPT_CHARS]
    return (
        f"- [{detail.slug}] {detail.title}"
        f" | 国别 {'/'.join(detail.countries) or cand.country_code}"
        f" | 复核 {cand.review_state}"
        f" | 费用 {detail.cost or '官方来源未说明'}"
        f" | 周期 {detail.duration or '官方来源未说明'}"
        f" | 引文 {len(detail.sources)} 条"
        f" | 适用范围 {scope}"
    )


def search_entries(
    session: Session,
    clock: Clock,
    settings: Settings,
    ledger: Ledger,
    extraction: ExtractedContext,
    args: dict,
) -> ToolResult:
    """Retrieve published entries for one country and absorb them into the ledger."""
    country = str(args.get("country", "")).strip().upper()
    if not _ISO2_RE.match(country):
        return ToolResult("参数错误：country 必须是 2 位大写国家代码（ISO 3166-1 alpha-2）", 0, len(ledger.details))

    probes = _clean_probes(args.get("probes"), extraction)
    probe_ctx = replace(extraction, destination_country=country, topic_probes=probes)
    cands = retrieve_for_country(
        session, clock, country, probe_ctx, settings.decision_max_candidates
    )
    added = ledger.absorb(cands)

    projected = ledger.project(country)[: settings.decision_max_candidates]
    lines = [_format_candidate_line(cand) for cand in projected]
    if not lines:
        lines.append(f"（{country} 暂无已公开条目）")
    return ToolResult("\n".join(lines), added, len(ledger.details))


def get_entry(
    session: Session,
    clock: Clock,
    settings: Settings,  # noqa: ARG001 - uniform tool signature
    ledger: Ledger,
    extraction: ExtractedContext,  # noqa: ARG001 - uniform tool signature
    args: dict,
) -> ToolResult:
    """Fetch one published entry by slug and absorb it into the ledger."""
    slug = str(args.get("slug", "")).strip()[:_MAX_SLUG_CHARS]
    if not slug:
        return ToolResult("参数错误：slug 不能为空", 0, len(ledger.details))

    entry = repo.get_entry(session, slug)
    if entry is None or entry.status not in repo.PUBLIC_STATUSES:
        return ToolResult(f"条目不存在或未公开：{slug}", 0, len(ledger.details))

    detail = content_service.entry_detail(session, entry, clock.today())
    if detail.review_state == "draft":
        return ToolResult(f"条目未公开：{slug}", 0, len(ledger.details))

    cand = VerifiedCandidate(
        country_code=detail.countries[0] if detail.countries else "",
        detail=detail,
        unverified_notes_by_source_id=parse_unverified_sources(detail),
    )
    added = ledger.absorb([cand])
    return ToolResult(
        f"[{detail.slug}] {detail.title}"
        f"\n国别：{'/'.join(detail.countries) or '未标注'}"
        f"\n复核状态：{detail.review_state}"
        f"\n费用：{detail.cost or '官方来源未说明'}"
        f"\n办理周期：{detail.duration or '官方来源未说明'}"
        f"\n适用范围：{detail.scope}"
        f"\n正文节选：{(detail.body_md or '')[:_BODY_EXCERPT_CHARS]}",
        added,
        len(ledger.details),
    )


def zhihu_demand(
    session: Session,  # noqa: ARG001 - uniform tool signature
    clock: Clock,  # noqa: ARG001 - uniform tool signature
    settings: Settings,
    ledger: Ledger,
    extraction: ExtractedContext,
    args: dict,
) -> ToolResult:
    """Read community discussion on Zhihu as a *demand signal*, never as evidence.

    Hard boundary: nothing this tool returns may become a ``DecisionCitation``.
    The whole product rests on "every conclusion traces to official text with a
    verification date", and Zhihu is user-generated content. If a Zhihu number
    could enter a citation, ``_assert_amounts_grounded`` would be defeated,
    because a quoted figure from an answer looks just as "sourced" as one from
    a regulator.

    Accordingly this tool returns ``added=0``: it never writes to the ledger,
    so the finalize stage cannot cite it. Its output is labelled as community
    discussion and is only useful for deciding what to ask or what entry to
    write next.
    """
    total = len(ledger.details)
    if not settings.zhihu_configured:
        return ToolResult("知乎内容源未配置，本轮跳过社区信号。", 0, total)

    # Imported here so the agent package does not hard-depend on the Zhihu
    # feature being present or enabled.
    from ...services import zhihu as zhihu_service
    from ...services.zhihu_client import ZhihuClient, ZhihuError

    raw_query = str(args.get("query", "")).strip()
    if not raw_query:
        country_name = extraction.country_names.get(
            extraction.destination_country or "", extraction.destination_country or ""
        )
        raw_query = " ".join(
            part for part in (country_name, extraction.product or "", "清关 认证") if part
        ).strip()
    if not raw_query:
        return ToolResult("参数错误：query 为空且无法从已知条件推断", 0, total)

    assert settings.zhihu_access_secret is not None
    client = ZhihuClient(
        access_secret=settings.zhihu_access_secret,
        base_url=settings.zhihu_base_url,
        timeout_seconds=settings.zhihu_timeout_seconds,
    )
    # Recommendations are the endpoint built for demand discovery, and they use
    # the separate question_discovery quota; free-text search is the fallback so
    # one exhausted budget group does not blind the planner entirely.
    try:
        result = zhihu_service.recommend_questions(client, raw_query, 5)
        source_label = "知乎问题推荐"
    except (ZhihuError, ValueError, zhihu_service.ZhihuNotConfigured):
        try:
            result = zhihu_service.search_questions(client, raw_query, 5)
            source_label = "知乎站内搜索"
        except (ZhihuError, ValueError, zhihu_service.ZhihuNotConfigured):
            return ToolResult("知乎检索暂时不可用，本轮跳过社区信号。", 0, total)

    lines = [
        "以下为知乎社区讨论（用户生成内容，非官方要求，不得作为合规依据或引文）：",
        f"检索方式：{source_label}",
        f"检索词：{result['query']}",
    ]
    for item in result["items"]:
        lines.append(f"- {item['title']}（{item['url']}）")
    if len(lines) == 3:
        lines.append("（未检索到相关社区讨论）")
    # added=0 on purpose: community content never enters the evidence ledger.
    return ToolResult("\n".join(lines), 0, total)


TOOLS = {
    "search_entries": search_entries,
    "get_entry": get_entry,
    "zhihu_demand": zhihu_demand,
}

TOOL_DESCRIPTIONS = {
    "search_entries": "按国家检索已公开条目并记入台账，args: {country: ISO2 国家代码, probes: string[] 检索词}",
    "get_entry": "按 slug 读取单条已公开条目的适用范围与正文节选，args: {slug: string}",
    "zhihu_demand": (
        "查知乎社区讨论，仅用于判断该问题是否为普遍痛点；"
        "返回内容是用户生成内容，不得作为合规依据、不得引用、不得写入结论，"
        "args: {query: string}"
    ),
}
