"""Country core controls and port pages for the static site.

These two content types live only in ``content_seed`` and the static export
(they have no database tables or API routes yet). Every claim on them must
point back to a published entry or carry its own official source, so the
export refuses to build when a reference is broken:

- ``country_controls.json``: one card per country. Each control row names the
  entry it summarises; the entry must be published and cover that country.
- ``ports/<slug>.json``: one page per port. Related entries must exist, the
  countries served must have a control card, and every source needs an HTTPS
  URL and a verbatim quote.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CONTROL_LABELS = {"认证", "单据", "放行", "注意"}


class ExtrasError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


def _read(path: Path, errors: list[str]) -> Any:
    try:
        return json.loads(path.read_text("utf-8"))
    except FileNotFoundError:
        errors.append(f"{path.name}: 文件不存在")
    except json.JSONDecodeError as exc:
        errors.append(f"{path.name}: JSON 解析失败 {exc}")
    return None


def _str(errors: list[str], where: str, value: Any, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{where}: 必须是非空字符串")
        return None
    return value.strip()


def build_extras(source: Path, cards: list[dict]) -> dict[str, Any]:
    """Validate the seed files against the exported entry cards.

    Returns ``{"controls": [...], "ports": [...], "port_pages": {slug: page}}``.
    Raises :class:`ExtrasError` listing every problem found.
    """
    errors: list[str] = []
    by_slug = {card["slug"]: card for card in cards}

    ports_dir = source / "ports"
    raw_ports = []
    if ports_dir.is_dir():
        for path in sorted(ports_dir.glob("*.json")):
            data = _read(path, errors)
            if data is not None:
                raw_ports.append((path.name, data))
    port_slugs = {
        data.get("slug") for _, data in raw_ports if isinstance(data, dict)
    }

    raw_controls = _read(source / "country_controls.json", errors)
    controls: list[dict] = []
    control_codes: set[str] = set()
    if raw_controls is not None and not isinstance(raw_controls, list):
        errors.append("country_controls.json: 顶层必须是数组")
        raw_controls = []
    for index, item in enumerate(raw_controls or []):
        where = f"country_controls.json[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: 必须是对象")
            continue
        code = _str(errors, f"{where}.code", item.get("code"))
        if code and not re.fullmatch(r"[A-Z]{2}", code):
            errors.append(f"{where}.code: 必须是两位大写国别代码")
        if code in control_codes:
            errors.append(f"{where}.code: 重复的国别 {code}")
        control_codes.add(code or "")
        name = _str(errors, f"{where}.name", item.get("name"))
        regulator = _str(errors, f"{where}.regulator", item.get("regulator"))
        mode = _str(errors, f"{where}.mode", item.get("mode"))
        attention = bool(item.get("attention", False))
        rows_out = []
        entry_slugs: list[str] = []
        rows = item.get("controls")
        if not isinstance(rows, list) or not 2 <= len(rows) <= 4:
            errors.append(f"{where}.controls: 必须是 2～4 行")
            rows = []
        for r_index, row in enumerate(rows):
            r_where = f"{where}.controls[{r_index}]"
            if not isinstance(row, dict):
                errors.append(f"{r_where}: 必须是对象")
                continue
            label = _str(errors, f"{r_where}.label", row.get("label"))
            if label and label not in CONTROL_LABELS:
                errors.append(f"{r_where}.label: 只能是 {'、'.join(sorted(CONTROL_LABELS))}")
            text = _str(errors, f"{r_where}.text", row.get("text"))
            entry = _str(errors, f"{r_where}.entry", row.get("entry"))
            card = by_slug.get(entry or "")
            if entry and card is None:
                errors.append(f"{r_where}.entry: 条目 {entry} 不存在或未公开")
            elif card is not None and code and code not in card["countries"]:
                errors.append(f"{r_where}.entry: 条目 {entry} 不涉及 {code}")
            if card is not None:
                entry_slugs.append(card["slug"])
            rows_out.append(
                {
                    "label": label,
                    "text": text,
                    "entry_slug": entry,
                    "entry_title": card["title"] if card else None,
                }
            )
        ports = item.get("ports", [])
        if not isinstance(ports, list):
            errors.append(f"{where}.ports: 必须是数组")
            ports = []
        for p in ports:
            if p not in port_slugs:
                errors.append(f"{where}.ports: 港口 {p} 不存在")
        country_cards = [c for c in cards if code in c["countries"]]
        if code and not country_cards:
            errors.append(f"{where}: {code} 没有公开条目，不能放核心管控卡")
        verified = sorted(by_slug[s]["last_verified"] for s in set(entry_slugs))
        controls.append(
            {
                "code": code,
                "name": name,
                "regulator": regulator,
                "mode": mode,
                "attention": attention,
                "controls": rows_out,
                "ports": ports,
                "entry_count": len(country_cards),
                # 卡片上的核验日期取所引条目里最早的一次，避免把旧结论显示成新核验
                "last_verified": verified[0] if verified else None,
            }
        )

    port_index: list[dict] = []
    port_pages: dict[str, dict] = {}
    source_id = 1
    for file_name, data in raw_ports:
        where = f"ports/{file_name}"
        if not isinstance(data, dict):
            errors.append(f"{where}: 必须是对象")
            continue
        slug = _str(errors, f"{where}.slug", data.get("slug"))
        if slug and (not SLUG_RE.fullmatch(slug) or f"{slug}.json" != file_name):
            errors.append(f"{where}.slug: 必须是小写短横线格式且与文件名一致")
        name = _str(errors, f"{where}.name", data.get("name"))
        name_en = _str(errors, f"{where}.nameEn", data.get("nameEn"))
        country = _str(errors, f"{where}.country", data.get("country"))
        role = _str(errors, f"{where}.role", data.get("role"))
        summary = _str(errors, f"{where}.summary", data.get("summary"))
        authorities = data.get("authorities")
        if not isinstance(authorities, list) or not authorities:
            errors.append(f"{where}.authorities: 必须是非空数组")
            authorities = []
        serves = data.get("serves")
        if not isinstance(serves, list) or not serves:
            errors.append(f"{where}.serves: 必须是非空数组")
            serves = []
        for code in serves:
            if code not in control_codes:
                errors.append(f"{where}.serves: {code} 没有核心管控卡")
        verified = data.get("lastVerified")
        if not isinstance(verified, str) or not DATE_RE.fullmatch(verified):
            errors.append(f"{where}.lastVerified: 必须是 YYYY-MM-DD")
        sections = []
        for s_index, section in enumerate(data.get("sections") or []):
            s_where = f"{where}.sections[{s_index}]"
            title = _str(errors, f"{s_where}.title", section.get("title"))
            items = section.get("items")
            if not isinstance(items, list) or not items:
                errors.append(f"{s_where}.items: 必须是非空数组")
                items = []
            sections.append(
                {
                    "title": title,
                    "kind": section.get("kind", "list"),
                    "items": [
                        {
                            "title": _str(errors, f"{s_where}.items[{i}].title", it.get("title")),
                            "detail": _str(
                                errors, f"{s_where}.items[{i}].detail", it.get("detail"),
                                optional=True,
                            ),
                        }
                        for i, it in enumerate(items)
                    ],
                }
            )
        if not sections:
            errors.append(f"{where}.sections: 至少一节")
        related = []
        for slug_ref in data.get("relatedEntries") or []:
            card = by_slug.get(slug_ref)
            if card is None:
                errors.append(f"{where}.relatedEntries: 条目 {slug_ref} 不存在或未公开")
            else:
                related.append(card)
        sources = []
        for q_index, src in enumerate(data.get("sources") or []):
            q_where = f"{where}.sources[{q_index}]"
            url = _str(errors, f"{q_where}.url", src.get("url"))
            if url and not url.startswith("https://"):
                errors.append(f"{q_where}.url: 必须是 HTTPS 地址")
            published = src.get("publishedAt")
            if published is not None and not (
                isinstance(published, str) and DATE_RE.fullmatch(published)
            ):
                errors.append(f"{q_where}.publishedAt: 必须是 YYYY-MM-DD 或 null")
            sources.append(
                {
                    "id": source_id,
                    "entry_slug": "",
                    "publisher": _str(errors, f"{q_where}.publisher", src.get("publisher")),
                    "title": _str(errors, f"{q_where}.title", src.get("title")),
                    "url": url,
                    "published_at": published,
                    "quote": _str(errors, f"{q_where}.quote", src.get("quote")),
                }
            )
            source_id += 1
        if not sources:
            errors.append(f"{where}.sources: 至少一条官方来源")
        card = {
            "slug": slug,
            "name": name,
            "name_en": name_en,
            "country": country,
            "role": role,
            "summary": summary,
            "serves": serves,
            "last_verified": verified,
        }
        port_index.append(card)
        port_pages[slug or file_name] = {
            **card,
            "authorities": authorities,
            "sections": sections,
            "notes": [n for n in data.get("notes") or [] if isinstance(n, str)],
            "related_entries": related,
            "sources": sources,
        }

    if errors:
        raise ExtrasError(errors)
    # 港口按核心管控卡的国家顺序排列，与首页卡片一致
    order = {c["code"]: i for i, c in enumerate(controls)}
    port_index.sort(key=lambda p: (order.get(p["country"], len(order)), p["slug"]))
    return {"controls": controls, "ports": port_index, "port_pages": port_pages}
