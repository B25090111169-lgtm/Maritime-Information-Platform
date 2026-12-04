"""Domain rules: public boundary, review state, card/detail assembly."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from ..core.clock import Clock
from ..models import Category, Changelog, Country, Entry, Path as PathModel, Provider
from ..repositories import content as repo
from ..schemas.dto import (
    CategoryOut,
    CategoryRef,
    ChangeRecord,
    CountryOut,
    CountrySection,
    EntryCard,
    EntryDetail,
    PathSummary,
    ProviderOut,
    SourceRecord,
    StepOut,
)

COUNTRY_SECTIONS: tuple[tuple[str, str, tuple[str, ...], tuple[str, ...]], ...] = (
    (
        "access",
        "准入认证",
        (
            "import-market-access",
            "product-certification",
            "labelling-and-packaging",
            "quality-inspection",
        ),
        ("准入", "认证", "检验", "标签"),
    ),
    (
        "tax",
        "税务关务",
        ("customs-clearance", "duties-and-taxes", "value-added-tax", "rules-of-origin"),
        ("税务", "关务", "清关", "关税", "原产地"),
    ),
    ("logistics", "物流仓储", ("logistics-and-transport", "warehousing"), ("物流", "运输", "仓储")),
    (
        "payment",
        "支付回流",
        ("payment-settlement", "foreign-exchange-repatriation"),
        ("支付", "结算", "外汇", "回流"),
    ),
)

RECENT_DAYS = 7


class NotFound(Exception):
    pass


def review_due_date(entry: Entry) -> date:
    return entry.last_verified + timedelta(days=entry.review_cycle_days)


def review_state(entry: Entry, today: date) -> str:
    if entry.status == "draft":
        return "draft"
    if entry.status == "expired":
        return "expired"
    return "due" if today >= review_due_date(entry) else "current"


def entry_card(entry: Entry, today: date) -> EntryCard:
    return EntryCard(
        slug=entry.slug,
        title=entry.title,
        category=CategoryRef(
            id=entry.category.id, slug=entry.category.slug, name=entry.category.name
        ),
        countries=[link.country_code for link in entry.country_links],
        industries=[link.industry for link in entry.industry_links],
        audience=[link.audience for link in entry.audience_links],
        summary=entry.summary,
        cost=entry.cost,
        cost_kind=entry.cost_kind,
        duration=entry.duration,
        last_verified=entry.last_verified,
        review_due_date=review_due_date(entry),
        status=entry.status,
        review_state=review_state(entry, today),
    )


def entry_detail(session: Session, entry: Entry, today: date) -> EntryDetail:
    card = entry_card(entry, today)
    related: list[EntryCard] = []
    if entry.relations:
        related_map = repo.entries_by_slugs(session, [rel.related_slug for rel in entry.relations])
        for rel in entry.relations:
            target = related_map.get(rel.related_slug)
            if target is not None:
                related.append(entry_card(target, today))
    return EntryDetail(
        **card.model_dump(),
        scope=entry.scope,
        body_md=entry.body_md,
        steps=[
            StepOut(order=step.sort_order, title=step.title, detail=step.detail)
            for step in entry.steps
        ],
        pitfalls=list(entry.pitfalls or []),
        effective_from=entry.effective_from,
        review_cycle_days=entry.review_cycle_days,
        sources=[
            SourceRecord(
                id=source.id,
                entry_slug=source.entry_slug,
                publisher=source.publisher,
                title=source.title,
                url=source.url,
                published_at=source.published_at,
                quote=source.quote,
            )
            for source in entry.sources
        ],
        related_entries=related,
    )


def category_out(category: Category) -> CategoryOut:
    return CategoryOut(
        id=category.id,
        slug=category.slug,
        name=category.name,
        parent_id=category.parent_id,
        order=category.sort_order,
    )


def path_summary(path: PathModel) -> PathSummary:
    return PathSummary(slug=path.slug, title=path.title, summary=path.summary)


def change_record(change: Changelog, entry_title: str) -> ChangeRecord:
    return ChangeRecord(
        id=change.id,
        entry_slug=change.entry_slug,
        entry_title=entry_title,
        date=change.date,
        change_type=change.change_type,
        before=change.before,
        after=change.after,
        editor=change.editor,
    )


def provider_out(provider: Provider) -> ProviderOut:
    return ProviderOut(
        id=provider.id,
        name=provider.name,
        type=provider.type,
        countries=[link.country_code for link in provider.country_links],
        services=[link.service for link in provider.service_links],
        pricing_model=provider.pricing_model,
        website=provider.website,
        verified_at=provider.verified_at,
        is_sponsor=provider.is_sponsor,
    )


def resolve_category(session: Session, slug: str) -> Category:
    category = repo.get_category_by_slug(session, slug)
    if category is None:
        raise NotFound(f"分类 {slug} 不存在")
    return category


def resolve_country(session: Session, code: str) -> Country:
    normalised = (code or "").strip().upper()
    if not normalised.isalpha() or len(normalised) != 2:
        raise NotFound(f"国别 {code} 不存在")
    country = repo.get_country(session, normalised)
    if country is None:
        raise NotFound(f"国别 {code} 不存在")
    return country


def country_sections(session: Session, code: str, today: date) -> list[CountrySection]:
    entries = repo.list_entries_for_country(session, code)
    sections: list[CountrySection] = []
    for key, title, category_ids, markers in COUNTRY_SECTIONS:
        selected: list[Entry] = []
        seen: set[str] = set()
        for entry in entries:
            if entry.slug in seen:
                continue
            matches_category = entry.category_id in category_ids
            matches_industry = any(
                marker in industry for industry in [link.industry for link in entry.industry_links]
                for marker in markers
            )
            if matches_category or matches_industry:
                selected.append(entry)
                seen.add(entry.slug)
        sections.append(
            CountrySection(
                key=key,  # type: ignore[arg-type]
                title=title,
                entries=[entry_card(entry, today) for entry in selected],
            )
        )
    return sections


def recent_changes(session: Session, today: date, days: int = RECENT_DAYS) -> list[ChangeRecord]:
    """Inclusive window ``[today - days, today]``, matching the old site."""
    rows, _ = repo.changelogs_page(
        session,
        entry_slug=None,
        start=today - timedelta(days=days),
        end=today,
        offset=0,
        limit=100,
    )
    return [change_record(change, title) for change, title in rows]


def latest_entries(session: Session, today: date, limit: int = 5) -> list[EntryCard]:
    entries = repo.list_entries(session, limit=limit)
    return [entry_card(entry, today) for entry in entries]


def home_payload(session: Session, today: date) -> dict:
    return {
        "categories": [category_out(c) for c in repo.list_categories(session)],
        "featured_paths": [path_summary(p) for p in repo.list_paths(session)],
        "recent_changes": recent_changes(session, today),
        "latest_entries": latest_entries(session, today),
    }


def catalog(session: Session) -> dict:
    return {
        "categories": [category_out(c) for c in repo.list_categories(session)],
        "countries": [CountryOut(code=c.code, name=c.name) for c in repo.list_countries(session)],
        "paths": [path_summary(p) for p in repo.list_paths(session)],
    }


def stats(session: Session) -> dict:
    return {
        "public_entry_count": repo.count_public_entries(session),
        "source_count": repo.count_sources(session),
        "changelog_count": repo.count_changelogs(session),
    }


def sources_page(session: Session, *, entry_slug: str | None, page: int, page_size: int) -> dict:
    if entry_slug is not None and not repo.entry_exists_public(session, entry_slug):
        raise NotFound(f"条目 {entry_slug} 不存在或未公开")
    rows, total = repo.sources_page(
        session, entry_slug=entry_slug, offset=(page - 1) * page_size, limit=page_size
    )
    return {
        "items": [
            {
                "id": row.id,
                "entry_slug": row.entry_slug,
                "publisher": row.publisher,
                "title": row.title,
                "url": row.url,
                "published_at": row.published_at,
                "quote": row.quote,
                "entry_title": entry_title,
            }
            for row, entry_title in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def changelogs_page(
    session: Session, *, entry_slug: str | None, page: int, page_size: int
) -> dict:
    if entry_slug is not None and not repo.entry_exists_public(session, entry_slug):
        raise NotFound(f"条目 {entry_slug} 不存在或未公开")
    rows, total = repo.changelogs_page(
        session,
        entry_slug=entry_slug,
        start=None,
        end=None,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return {
        "items": [change_record(change, title) for change, title in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def entries_page(
    session: Session,
    clock: Clock,
    *,
    category: str | None,
    countries: list[str],
    industries: list[str],
    audiences: list[str],
    cost: str | None,
    updated: str | None,
    page: int,
    page_size: int,
) -> dict:
    today = clock.today()
    category_id = None
    if category is not None:
        category_id = resolve_category(session, category).id
    updated_days = None
    if updated not in (None, "all"):
        updated_days = int(updated)
    total = repo.count_entries(
        session,
        category_id=category_id,
        countries=countries,
        industries=industries,
        audiences=audiences,
        cost_kind=cost,
        updated_days=updated_days,
        today=today,
    )
    window = (
        []
        if total == 0
        else repo.list_entries(
            session,
            category_id=category_id,
            countries=countries,
            industries=industries,
            audiences=audiences,
            cost_kind=cost,
            updated_days=updated_days,
            today=today,
            offset=(page - 1) * page_size,
            limit=page_size,
        )
    )
    facet_countries, facet_industries, facet_audiences = repo.facet_values(
        session, category_id=category_id
    )
    return {
        "items": [entry_card(entry, today) for entry in window],
        "total": total,
        "page": page,
        "page_size": page_size,
        "facets": {
            "countries": facet_countries,
            "industries": facet_industries,
            "audiences": facet_audiences,
        },
    }


def country_payload(session: Session, code: str, clock: Clock) -> dict:
    country = resolve_country(session, code)
    today = clock.today()
    sections = country_sections(session, country.code, today)
    if not any(section.entries for section in sections):
        raise NotFound(f"国别 {code} 暂无公开条目")
    return {"code": country.code, "name": country.name, "sections": sections}


def path_payload(session: Session, slug: str, clock: Clock) -> dict:
    path = repo.get_path(session, slug)
    if path is None:
        raise NotFound(f"路径 {slug} 不存在")
    today = clock.today()
    steps = []
    for step in sorted(path.steps, key=lambda item: item.sort_order):
        entry = step.entry
        if entry is None or entry.status not in ("published", "expired"):
            continue
        steps.append(
            {"order": step.sort_order, "note": step.note, "entry": entry_card(entry, today)}
        )
    return {"slug": path.slug, "title": path.title, "summary": path.summary, "steps": steps}


def providers_payload(
    session: Session,
    *,
    country: str | None = None,
    service: str | None = None,
) -> dict:
    normalised_country = (country or "").strip().upper() or None
    normalised_service = (service or "").strip() or None
    providers = repo.list_providers(
        session, country=normalised_country, service=normalised_service
    )
    countries, services = repo.provider_facets(session)
    return {
        "items": [provider_out(provider) for provider in providers],
        "facets": {"countries": countries, "services": services},
    }
