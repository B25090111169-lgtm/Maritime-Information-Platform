"""Strict importer for the original ``content/`` JSON.

Contract:
* validate everything first, then write in a single transaction;
* errors carry ``文件:字段路径:原因`` so the source file and field are obvious;
* re-running the same input leaves row counts unchanged (natural-key upsert);
* missing master records never wipe the database, and submissions are untouched.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import (
    Category,
    Changelog,
    Country,
    Entry,
    EntryAudience,
    EntryCountry,
    EntryIndustry,
    EntryRelation,
    EntryStep,
    Path as PathModel,
    PathStep,
    Provider,
    ProviderCountry,
    ProviderService,
    Source,
)
from .normalize import build_search_text, is_valid_slug, markdown_to_text

# Initial country dictionary. Extending coverage requires editing this mapping
# deliberately - translated names are never guessed.
COUNTRY_NAMES: dict[str, str] = {
    "GH": "加纳",
    "KE": "肯尼亚",
    "NG": "尼日利亚",
    "TZ": "坦桑尼亚",
    "UG": "乌干达",
    "ZA": "南非",
    "AO": "安哥拉",
    "MZ": "莫桑比克",
    "CV": "佛得角",
    "GW": "几内亚比绍",
    "ST": "圣多美和普林西比",
}

ENTRY_STATUSES = {"draft", "published", "expired"}
CHANGE_TYPES = {"created", "updated", "verified", "expired"}
COST_KINDS = {"free", "paid", "unknown"}

# Explicit classification of the published batch: only entries whose cited
# sources actually list fees are marked ``paid``. Everything else is
# ``unknown``; a future import may carry an explicit ``costKind`` field.
COST_KIND_BY_SLUG: dict[str, str] = {
    "nigeria-soncap-building-materials": "paid",
    "uganda-pvoc-building-materials": "paid",
}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ImportError_(Exception):
    """Raised with a list of ``文件:字段路径:原因`` messages."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("\n".join(errors))


@dataclass
class ImportReport:
    dry_run: bool = False
    categories: int = 0
    countries: int = 0
    entries: int = 0
    sources: int = 0
    steps: int = 0
    paths: int = 0
    providers: int = 0
    changelogs: int = 0
    diffs: list[str] = field(default_factory=list)

    def summary(self) -> str:
        prefix = "[dry-run] " if self.dry_run else ""
        return (
            f"{prefix}分类 {self.categories}｜国别 {self.countries}｜条目 {self.entries}"
            f"｜引文 {self.sources}｜步骤 {self.steps}｜路径 {self.paths}"
            f"｜服务商 {self.providers}｜变更记录 {self.changelogs}"
        )


@dataclass
class _EntryPayload:
    raw: dict[str, Any]
    slug: str
    category_id: str
    countries: list[str]
    industries: list[str]
    audience: list[str]
    steps: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    related: list[str]


def _err(errors: list[str], file: str, path: str, reason: str) -> None:
    errors.append(f"{file}:{path}:{reason}")


def _require_str(
    errors: list[str], file: str, path: str, value: Any, *, allow_empty: bool = False
) -> str | None:
    if not isinstance(value, str):
        _err(errors, file, path, "必须是字符串")
        return None
    if not allow_empty and not value.strip():
        _err(errors, file, path, "不能为空")
        return None
    return value


def _require_str_list(
    errors: list[str], file: str, path: str, value: Any, *, unique: bool = True
) -> list[str]:
    if not isinstance(value, list):
        _err(errors, file, path, "必须是字符串数组")
        return []
    out: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            _err(errors, file, f"{path}[{index}]", "必须是非空字符串")
            continue
        if unique and item in out:
            _err(errors, file, f"{path}[{index}]", f"重复值 {item}")
            continue
        out.append(item)
    return out


def _parse_date(errors: list[str], file: str, path: str, value: Any) -> date | None:
    if not isinstance(value, str) or not _DATE_RE.match(value):
        _err(errors, file, path, "日期必须为 YYYY-MM-DD")
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        _err(errors, file, path, "不是真实存在的日期")
        return None


def _validate_https(errors: list[str], file: str, path: str, value: Any) -> str | None:
    text = _require_str(errors, file, path, value)
    if text is None:
        return None
    parsed = urlparse(text)
    if parsed.scheme != "https":
        _err(errors, file, path, "链接必须使用 HTTPS")
        return None
    if not parsed.hostname:
        _err(errors, file, path, "链接缺少主机名")
        return None
    if parsed.username or parsed.password:
        _err(errors, file, path, "链接不得内嵌账号密码")
        return None
    return text


def _read_json(errors: list[str], path: Path) -> Any:
    if not path.exists():
        _err(errors, path.name, "-", "文件不存在")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        _err(errors, path.name, "-", "必须以 UTF-8 编码")
    except json.JSONDecodeError as exc:
        _err(errors, path.name, "-", f"JSON 解析失败（第 {exc.lineno} 行）")
    return None


def _cost_kind(slug: str, raw: dict[str, Any], errors: list[str], file: str) -> str:
    explicit = raw.get("costKind")
    if explicit is not None:
        if explicit not in COST_KINDS:
            _err(errors, file, "costKind", "必须是 free/paid/unknown")
            return "unknown"
        return explicit
    if raw.get("cost") is None:
        return "unknown"
    return COST_KIND_BY_SLUG.get(slug, "unknown")


def _change_import_key(index: int, raw: dict[str, Any]) -> str:
    canonical = json.dumps(
        {
            "date": raw.get("date"),
            "entryId": raw.get("entryId"),
            "changeType": raw.get("changeType"),
            "before": raw.get("before"),
            "after": raw.get("after"),
            "editor": raw.get("editor"),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_and_validate(source: Path) -> tuple[
    list[dict[str, Any]], list[_EntryPayload], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]
]:
    """Read every input file; return validated payloads or raise ImportError_."""
    errors: list[str] = []

    categories_raw = _read_json(errors, source / "categories.json")
    entries_dir = source / "entries"
    if not entries_dir.is_dir():
        _err(errors, "entries/", "-", "目录不存在")
        entries_raw: list[tuple[str, Any]] = []
    else:
        entries_raw = [
            (f"entries/{path.name}", _read_json(errors, path))
            for path in sorted(entries_dir.glob("*.json"))
        ]
    paths_raw = _read_json(errors, source / "paths.json")
    providers_raw = _read_json(errors, source / "providers.json")
    changelogs_raw = _read_json(errors, source / "changelogs.json")

    if not isinstance(categories_raw, list):
        _err(errors, "categories.json", "-", "顶层必须是数组")
        categories_raw = []
    if not isinstance(paths_raw, list):
        _err(errors, "paths.json", "-", "顶层必须是数组")
        paths_raw = []
    if not isinstance(providers_raw, list):
        _err(errors, "providers.json", "-", "顶层必须是数组")
        providers_raw = []
    if not isinstance(changelogs_raw, list):
        _err(errors, "changelogs.json", "-", "顶层必须是数组")
        changelogs_raw = []

    categories: list[dict[str, Any]] = []
    seen_category_ids: set[str] = set()
    seen_category_slugs: set[str] = set()
    for index, item in enumerate(categories_raw):
        if not isinstance(item, dict):
            _err(errors, "categories.json", f"[{index}]", "必须是对象")
            continue
        cid = _require_str(errors, "categories.json", f"[{index}].id", item.get("id"))
        slug = _require_str(errors, "categories.json", f"[{index}].slug", item.get("slug"))
        name = _require_str(errors, "categories.json", f"[{index}].name", item.get("name"))
        order = item.get("order")
        if not isinstance(order, int) or isinstance(order, bool):
            _err(errors, "categories.json", f"[{index}].order", "必须是整数")
            order = 0
        parent = item.get("parentId")
        if parent is not None and not isinstance(parent, str):
            _err(errors, "categories.json", f"[{index}].parentId", "必须是字符串或 null")
            parent = None
        if slug is not None and not is_valid_slug(slug):
            _err(errors, "categories.json", f"[{index}].slug", "必须匹配 ^[a-z0-9]+(?:-[a-z0-9]+)*$")
        if cid is not None:
            if cid in seen_category_ids:
                _err(errors, "categories.json", f"[{index}].id", f"重复的分类 id {cid}")
            seen_category_ids.add(cid)
        if slug is not None:
            if slug in seen_category_slugs:
                _err(errors, "categories.json", f"[{index}].slug", f"重复的分类 slug {slug}")
            seen_category_slugs.add(slug)
        categories.append(
            {"id": cid, "slug": slug, "name": name, "parent_id": parent, "sort_order": order}
        )

    category_ids = {c["id"] for c in categories if c["id"]}
    for index, item in enumerate(categories):
        parent = item["parent_id"]
        if parent is not None and parent not in category_ids:
            _err(errors, "categories.json", f"[{index}].parentId", f"父分类 {parent} 不存在")

    entries: list[_EntryPayload] = []
    seen_slugs: set[str] = set()
    for file, raw in entries_raw:
        if not isinstance(raw, dict):
            _err(errors, file, "-", "顶层必须是对象")
            continue
        slug = _require_str(errors, file, "slug", raw.get("slug"))
        if slug is not None:
            if not is_valid_slug(slug):
                _err(errors, file, "slug", "必须匹配 ^[a-z0-9]+(?:-[a-z0-9]+)*$")
            if slug in seen_slugs:
                _err(errors, file, "slug", f"重复的条目 slug {slug}")
            seen_slugs.add(slug)
        category_id = _require_str(errors, file, "categoryId", raw.get("categoryId"))
        if category_id is not None and category_id not in category_ids:
            _err(errors, file, "categoryId", f"分类 {category_id} 不存在")
        _require_str(errors, file, "title", raw.get("title"))
        _require_str(errors, file, "summary", raw.get("summary"))
        _require_str(errors, file, "bodyMd", raw.get("bodyMd"))
        _require_str(errors, file, "scope", raw.get("scope"))

        countries = _require_str_list(errors, file, "countries", raw.get("countries"))
        for index, code in enumerate(countries):
            if code not in COUNTRY_NAMES:
                _err(errors, file, f"countries[{index}]", f"未在国别字典中的代码 {code}")
        industries = _require_str_list(errors, file, "industries", raw.get("industries"))
        audience = _require_str_list(errors, file, "audience", raw.get("audience"))
        _require_str_list(errors, file, "pitfalls", raw.get("pitfalls"), unique=False)

        for key in ("cost", "duration", "effectiveFrom"):
            if raw.get(key) is not None and not isinstance(raw.get(key), str):
                _err(errors, file, key, "必须是字符串或 null")
        effective_from = None
        if raw.get("effectiveFrom") is not None:
            effective_from = _parse_date(errors, file, "effectiveFrom", raw.get("effectiveFrom"))

        last_verified = _parse_date(errors, file, "lastVerified", raw.get("lastVerified"))
        cycle = raw.get("reviewCycleDays")
        if not isinstance(cycle, int) or isinstance(cycle, bool) or cycle <= 0:
            _err(errors, file, "reviewCycleDays", "必须是正整数")
            cycle = 1

        status = raw.get("status")
        if status not in ENTRY_STATUSES:
            _err(errors, file, "status", "必须是 draft/published/expired")

        steps: list[dict[str, Any]] = []
        steps_raw = raw.get("steps")
        if not isinstance(steps_raw, list) or not steps_raw:
            _err(errors, file, "steps", "必须是非空数组")
            steps_raw = []
        for index, step in enumerate(steps_raw):
            if not isinstance(step, dict):
                _err(errors, file, f"steps[{index}]", "必须是对象")
                continue
            order = step.get("order")
            if not isinstance(order, int) or isinstance(order, bool):
                _err(errors, file, f"steps[{index}].order", "必须是整数")
                order = 0
            if order != index + 1:
                _err(errors, file, f"steps[{index}].order", f"步骤编号须从 1 连续递增，实际为 {order}")
            title = _require_str(errors, file, f"steps[{index}].title", step.get("title"))
            detail = _require_str(errors, file, f"steps[{index}].detail", step.get("detail"))
            steps.append({"sort_order": order, "title": title, "detail": detail})

        sources: list[dict[str, Any]] = []
        sources_raw = raw.get("sources")
        if not isinstance(sources_raw, list):
            _err(errors, file, "sources", "必须是数组")
            sources_raw = []
        for index, src in enumerate(sources_raw):
            if not isinstance(src, dict):
                _err(errors, file, f"sources[{index}]", "必须是对象")
                continue
            entry_id = _require_str(errors, file, f"sources[{index}].entryId", src.get("entryId"))
            if entry_id is not None and entry_id != slug:
                _err(errors, file, f"sources[{index}].entryId", f"与条目 slug {slug} 不一致")
            publisher = _require_str(errors, file, f"sources[{index}].publisher", src.get("publisher"))
            title = _require_str(errors, file, f"sources[{index}].title", src.get("title"))
            url = _validate_https(errors, file, f"sources[{index}].url", src.get("url"))
            quote = _require_str(errors, file, f"sources[{index}].quote", src.get("quote"))
            published_at = None
            if src.get("publishedAt") is not None:
                published_at = _parse_date(
                    errors, file, f"sources[{index}].publishedAt", src.get("publishedAt")
                )
            sources.append(
                {
                    "position": index + 1,
                    "publisher": publisher,
                    "title": title,
                    "url": url,
                    "published_at": published_at,
                    "quote": quote,
                }
            )

        related = _require_str_list(errors, file, "relatedIds", raw.get("relatedIds"))
        _cost_kind(slug or "", raw, errors, file)  # validate explicit field

        entries.append(
            _EntryPayload(
                raw=raw,
                slug=slug or "",
                category_id=category_id or "",
                countries=countries,
                industries=industries,
                audience=audience,
                steps=steps,
                sources=sources,
                related=related,
            )
        )

    # Cross-record references: entry relations and path steps must point at
    # entries that exist and are publicly visible.
    status_by_slug = {payload.slug: payload.raw.get("status") for payload in entries}
    for payload in entries:
        file = f"entries/{payload.slug}.json"
        for index, related in enumerate(payload.related):
            if related == payload.slug:
                _err(errors, file, f"relatedIds[{index}]", "不能引用自身")
            elif related not in status_by_slug:
                _err(errors, file, f"relatedIds[{index}]", f"关联条目 {related} 不存在")
            elif status_by_slug[related] != "published":
                _err(errors, file, f"relatedIds[{index}]", f"关联条目 {related} 不是公开条目")

    paths: list[dict[str, Any]] = []
    seen_path_slugs: set[str] = set()
    for index, item in enumerate(paths_raw):
        if not isinstance(item, dict):
            _err(errors, "paths.json", f"[{index}]", "必须是对象")
            continue
        slug = _require_str(errors, "paths.json", f"[{index}].slug", item.get("slug"))
        if slug is not None:
            if not is_valid_slug(slug):
                _err(errors, "paths.json", f"[{index}].slug", "slug 格式不合法")
            if slug in seen_path_slugs:
                _err(errors, "paths.json", f"[{index}].slug", f"重复的路径 slug {slug}")
            seen_path_slugs.add(slug)
        title = _require_str(errors, "paths.json", f"[{index}].title", item.get("title"))
        summary = _require_str(errors, "paths.json", f"[{index}].summary", item.get("summary"))
        steps_raw = item.get("steps")
        steps: list[dict[str, Any]] = []
        if not isinstance(steps_raw, list) or not steps_raw:
            _err(errors, "paths.json", f"[{index}].steps", "必须是非空数组")
            steps_raw = []
        for step_index, step in enumerate(steps_raw):
            if not isinstance(step, dict):
                _err(errors, "paths.json", f"[{index}].steps[{step_index}]", "必须是对象")
                continue
            order = step.get("order")
            if not isinstance(order, int) or isinstance(order, bool):
                _err(errors, "paths.json", f"[{index}].steps[{step_index}].order", "必须是整数")
                order = 0
            if order != step_index + 1:
                _err(
                    errors,
                    "paths.json",
                    f"[{index}].steps[{step_index}].order",
                    f"步骤编号须从 1 连续递增，实际为 {order}",
                )
            entry_id = _require_str(
                errors, "paths.json", f"[{index}].steps[{step_index}].entryId", step.get("entryId")
            )
            if entry_id is not None:
                if entry_id not in status_by_slug:
                    _err(
                        errors,
                        "paths.json",
                        f"[{index}].steps[{step_index}].entryId",
                        f"条目 {entry_id} 不存在",
                    )
                elif status_by_slug[entry_id] != "published":
                    _err(
                        errors,
                        "paths.json",
                        f"[{index}].steps[{step_index}].entryId",
                        f"条目 {entry_id} 不是公开条目",
                    )
            note = _require_str(errors, "paths.json", f"[{index}].steps[{step_index}].note", step.get("note"))
            steps.append({"sort_order": order, "entry_slug": entry_id, "note": note})
        paths.append(
            {"slug": slug, "title": title, "summary": summary, "position": index + 1, "steps": steps}
        )

    providers: list[dict[str, Any]] = []
    seen_provider_ids: set[str] = set()
    for index, item in enumerate(providers_raw):
        if not isinstance(item, dict):
            _err(errors, "providers.json", f"[{index}]", "必须是对象")
            continue
        pid = _require_str(errors, "providers.json", f"[{index}].id", item.get("id"))
        if pid is not None:
            if pid in seen_provider_ids:
                _err(errors, "providers.json", f"[{index}].id", f"重复的服务商 id {pid}")
            seen_provider_ids.add(pid)
        name = _require_str(errors, "providers.json", f"[{index}].name", item.get("name"))
        ptype = _require_str(errors, "providers.json", f"[{index}].type", item.get("type"))
        pricing = _require_str(errors, "providers.json", f"[{index}].pricingModel", item.get("pricingModel"))
        website = _validate_https(errors, "providers.json", f"[{index}].website", item.get("website"))
        verified_at = _parse_date(errors, "providers.json", f"[{index}].verifiedAt", item.get("verifiedAt"))
        is_sponsor = item.get("isSponsor")
        if not isinstance(is_sponsor, bool):
            _err(errors, "providers.json", f"[{index}].isSponsor", "必须是布尔值")
            is_sponsor = False
        countries = _require_str_list(errors, "providers.json", f"[{index}].countries", item.get("countries"))
        for code_index, code in enumerate(countries):
            if code not in COUNTRY_NAMES:
                _err(
                    errors,
                    "providers.json",
                    f"[{index}].countries[{code_index}]",
                    f"未在国别字典中的代码 {code}",
                )
        services = _require_str_list(errors, "providers.json", f"[{index}].services", item.get("services"))
        providers.append(
            {
                "id": pid,
                "name": name,
                "type": ptype,
                "pricing_model": pricing,
                "website": website,
                "verified_at": verified_at,
                "is_sponsor": is_sponsor,
                "position": index + 1,
                "countries": countries,
                "services": services,
            }
        )

    changelogs: list[dict[str, Any]] = []
    seen_change_keys: set[str] = set()
    for index, item in enumerate(changelogs_raw):
        if not isinstance(item, dict):
            _err(errors, "changelogs.json", f"[{index}]", "必须是对象")
            continue
        change_date = _parse_date(errors, "changelogs.json", f"[{index}].date", item.get("date"))
        entry_id = _require_str(errors, "changelogs.json", f"[{index}].entryId", item.get("entryId"))
        if entry_id is not None and entry_id not in status_by_slug:
            _err(errors, "changelogs.json", f"[{index}].entryId", f"条目 {entry_id} 不存在")
        change_type = item.get("changeType")
        if change_type not in CHANGE_TYPES:
            _err(errors, "changelogs.json", f"[{index}].changeType", "必须是 created/updated/verified/expired")
        before = item.get("before")
        if before is not None and not isinstance(before, str):
            _err(errors, "changelogs.json", f"[{index}].before", "必须是字符串或 null")
        after = _require_str(errors, "changelogs.json", f"[{index}].after", item.get("after"))
        editor = _require_str(errors, "changelogs.json", f"[{index}].editor", item.get("editor"))
        key = _change_import_key(index, item)
        if key in seen_change_keys:
            _err(errors, "changelogs.json", f"[{index}]", "与其它变更记录完全重复")
        seen_change_keys.add(key)
        changelogs.append(
            {
                "import_key": key,
                "entry_slug": entry_id,
                "date": change_date,
                "change_type": change_type,
                "before": before,
                "after": after,
                "editor": editor,
            }
        )

    if errors:
        raise ImportError_(errors)
    return categories, entries, paths, providers, changelogs


def _search_text_for(payload: _EntryPayload, source_titles: list[str], quotes: list[str]) -> str:
    raw = payload.raw
    parts = [
        raw.get("title") or "",
        raw.get("summary") or "",
        markdown_to_text(raw.get("bodyMd") or ""),
        raw.get("scope") or "",
        " ".join(f"{step['title']} {step['detail']}" for step in payload.steps),
        " ".join(source_titles),
        " ".join(quotes),
    ]
    return build_search_text(parts)


def _diff(label: str, before: Any, after: Any, diffs: list[str]) -> None:
    if before != after:
        diffs.append(f"{label}: {before!r} -> {after!r}")


def import_content(session: Session, source: Path, *, dry_run: bool = False) -> ImportReport:
    categories, entries, paths, providers, changelogs = load_and_validate(source)
    report = ImportReport(dry_run=dry_run)
    report.categories = len(categories)
    report.entries = len(entries)
    report.paths = len(paths)
    report.providers = len(providers)
    report.changelogs = len(changelogs)
    report.sources = sum(len(payload.sources) for payload in entries)
    report.steps = sum(len(payload.steps) for payload in entries)
    report.countries = len({code for payload in entries for code in payload.countries})

    if dry_run:
        return report

    # --- countries -------------------------------------------------------
    for code, name in COUNTRY_NAMES.items():
        existing = session.get(Country, code)
        if existing is None:
            session.add(Country(code=code, name=name))
        elif existing.name != name:
            existing.name = name

    # --- categories ------------------------------------------------------
    for item in categories:
        row = session.get(Category, item["id"])
        if row is None:
            session.add(Category(**item))
            report.diffs.append(f"category {item['id']}: created")
        else:
            before = (row.slug, row.name, row.parent_id, row.sort_order)
            after = (item["slug"], item["name"], item["parent_id"], item["sort_order"])
            if before != after:
                report.diffs.append(f"category {item['id']}: updated")
            row.slug = item["slug"]
            row.name = item["name"]
            row.parent_id = item["parent_id"]
            row.sort_order = item["sort_order"]
    session.flush()

    # --- entries (master records first, then relations) -------------------
    for payload in entries:
        raw = payload.raw
        search_text = _search_text_for(
            payload,
            [src["title"] or "" for src in payload.sources],
            [src["quote"] or "" for src in payload.sources],
        )
        row = session.get(Entry, payload.slug)
        values = {
            "category_id": payload.category_id,
            "title": raw["title"],
            "summary": raw["summary"],
            "body_md": raw["bodyMd"],
            "scope": raw["scope"],
            "cost": raw.get("cost"),
            "cost_kind": _cost_kind(payload.slug, raw, [], payload.slug),
            "duration": raw.get("duration"),
            "pitfalls": raw["pitfalls"],
            "effective_from": date.fromisoformat(raw["effectiveFrom"]) if raw.get("effectiveFrom") else None,
            "last_verified": date.fromisoformat(raw["lastVerified"]),
            "review_cycle_days": raw["reviewCycleDays"],
            "status": raw["status"],
            "search_text": search_text,
        }
        if row is None:
            row = Entry(slug=payload.slug, **values)
            session.add(row)
            report.diffs.append(f"entry {payload.slug}: created")
        else:
            for key, value in values.items():
                _diff(f"entry {payload.slug}.{key}", getattr(row, key), value, report.diffs)
                setattr(row, key, value)
        session.flush()

        # child collections: sync by parent dimension, preserving order
        session.execute(delete(EntryCountry).where(EntryCountry.entry_slug == payload.slug))
        for position, code in enumerate(payload.countries, start=1):
            session.add(
                EntryCountry(entry_slug=payload.slug, country_code=code, position=position)
            )
        session.execute(delete(EntryIndustry).where(EntryIndustry.entry_slug == payload.slug))
        for position, industry in enumerate(payload.industries, start=1):
            session.add(EntryIndustry(entry_slug=payload.slug, industry=industry, position=position))
        session.execute(delete(EntryAudience).where(EntryAudience.entry_slug == payload.slug))
        for position, audience in enumerate(payload.audience, start=1):
            session.add(EntryAudience(entry_slug=payload.slug, audience=audience, position=position))
        session.execute(delete(EntryStep).where(EntryStep.entry_slug == payload.slug))
        for step in payload.steps:
            session.add(EntryStep(entry_slug=payload.slug, **step))

        existing_sources = {
            src.position: src
            for src in session.scalars(select(Source).where(Source.entry_slug == payload.slug))
        }
        for src in payload.sources:
            row_src = existing_sources.pop(src["position"], None)
            if row_src is None:
                session.add(Source(entry_slug=payload.slug, **src))
                report.diffs.append(f"source {payload.slug}#{src['position']}: created")
            else:
                for key, value in src.items():
                    _diff(
                        f"source {payload.slug}#{src['position']}.{key}",
                        getattr(row_src, key),
                        value,
                        report.diffs,
                    )
                    setattr(row_src, key, value)
        for stale in existing_sources.values():
            session.delete(stale)
            report.diffs.append(f"source {payload.slug}#{stale.position}: removed")
        session.flush()

    for payload in entries:
        session.execute(delete(EntryRelation).where(EntryRelation.entry_slug == payload.slug))
        for position, related in enumerate(payload.related, start=1):
            session.add(
                EntryRelation(entry_slug=payload.slug, related_slug=related, position=position)
            )
    session.flush()

    # --- paths -----------------------------------------------------------
    for item in paths:
        row = session.get(PathModel, item["slug"])
        if row is None:
            session.add(
                PathModel(
                    slug=item["slug"],
                    title=item["title"],
                    summary=item["summary"],
                    position=item["position"],
                )
            )
            report.diffs.append(f"path {item['slug']}: created")
        else:
            _diff(f"path {item['slug']}.title", row.title, item["title"], report.diffs)
            row.title = item["title"]
            row.summary = item["summary"]
            row.position = item["position"]
        session.flush()
        session.execute(delete(PathStep).where(PathStep.path_slug == item["slug"]))
        for step in item["steps"]:
            session.add(PathStep(path_slug=item["slug"], **step))
    session.flush()

    # --- providers -------------------------------------------------------
    for item in providers:
        row = session.get(Provider, item["id"])
        values = {
            "name": item["name"],
            "type": item["type"],
            "pricing_model": item["pricing_model"],
            "website": item["website"],
            "verified_at": item["verified_at"],
            "is_sponsor": item["is_sponsor"],
            "position": item["position"],
        }
        if row is None:
            row = Provider(id=item["id"], **values)
            session.add(row)
            report.diffs.append(f"provider {item['id']}: created")
        else:
            for key, value in values.items():
                _diff(f"provider {item['id']}.{key}", getattr(row, key), value, report.diffs)
                setattr(row, key, value)
        session.flush()
        session.execute(delete(ProviderCountry).where(ProviderCountry.provider_id == item["id"]))
        for position, code in enumerate(item["countries"], start=1):
            session.add(
                ProviderCountry(provider_id=item["id"], country_code=code, position=position)
            )
        session.execute(delete(ProviderService).where(ProviderService.provider_id == item["id"]))
        for position, service in enumerate(item["services"], start=1):
            session.add(
                ProviderService(provider_id=item["id"], service=service, position=position)
            )
    session.flush()

    # --- changelogs ------------------------------------------------------
    existing_keys = set(session.scalars(select(Changelog.import_key)))
    for item in changelogs:
        if item["import_key"] in existing_keys:
            continue
        session.add(Changelog(**item))
        report.diffs.append(f"changelog {item['import_key'][:12]}: created")
    session.flush()

    return report
