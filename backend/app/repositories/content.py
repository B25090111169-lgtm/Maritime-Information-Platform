"""Query layer: only SQL and eager loading, no business rules."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date, timedelta

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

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

PUBLIC_STATUSES = ("published", "expired")


def _entry_options() -> tuple:
    return (
        selectinload(Entry.category),
        selectinload(Entry.country_links),
        selectinload(Entry.industry_links),
        selectinload(Entry.audience_links),
    )


def _detail_options() -> tuple:
    return _entry_options() + (
        selectinload(Entry.steps),
        selectinload(Entry.sources),
        selectinload(Entry.relations),
    )


def public_entries_stmt() -> Select[tuple[Entry]]:
    return (
        select(Entry)
        .where(Entry.status.in_(PUBLIC_STATUSES))
        .options(*_entry_options())
    )


def get_category_by_slug(session: Session, slug: str) -> Category | None:
    return session.scalar(select(Category).where(Category.slug == slug))


def list_categories(session: Session) -> list[Category]:
    return list(session.scalars(select(Category).order_by(Category.sort_order, Category.slug)))


def list_countries(session: Session) -> list[Country]:
    return list(session.scalars(select(Country).order_by(Country.code)))


def get_country(session: Session, code: str) -> Country | None:
    return session.get(Country, code)


def get_entry(session: Session, slug: str, *, include_non_public: bool = False) -> Entry | None:
    stmt = select(Entry).where(Entry.slug == slug).options(*_detail_options())
    if not include_non_public:
        stmt = stmt.where(Entry.status.in_(PUBLIC_STATUSES))
    return session.scalar(stmt)


def entry_exists_public(session: Session, slug: str) -> bool:
    return (
        session.scalar(
            select(func.count())
            .select_from(Entry)
            .where(Entry.slug == slug, Entry.status.in_(PUBLIC_STATUSES))
        )
        or 0
    ) > 0


def _apply_card_filters(
    stmt: Select,
    *,
    category_id: str | None,
    countries: Sequence[str] = (),
    industries: Sequence[str] = (),
    audiences: Sequence[str] = (),
    cost_kind: str | None = None,
    updated_days: int | None = None,
    today: date | None = None,
) -> Select:
    if category_id is not None:
        stmt = stmt.where(Entry.category_id == category_id)
    # AND semantics across time windows, single value per facet (mirrors UI).
    if countries:
        stmt = stmt.where(
            Entry.slug.in_(
                select(EntryCountry.entry_slug).where(EntryCountry.country_code.in_(countries))
            )
        )
    if industries:
        stmt = stmt.where(
            Entry.slug.in_(
                select(EntryIndustry.entry_slug).where(EntryIndustry.industry.in_(industries))
            )
        )
    if audiences:
        stmt = stmt.where(
            Entry.slug.in_(
                select(EntryAudience.entry_slug).where(EntryAudience.audience.in_(audiences))
            )
        )
    if cost_kind is not None:
        stmt = stmt.where(Entry.cost_kind == cost_kind)
    if updated_days is not None and today is not None:
        stmt = stmt.where(Entry.last_verified >= today - timedelta(days=updated_days))
    return stmt


def list_entries(
    session: Session,
    *,
    category_id: str | None = None,
    countries: Sequence[str] = (),
    industries: Sequence[str] = (),
    audiences: Sequence[str] = (),
    cost_kind: str | None = None,
    updated_days: int | None = None,
    today: date | None = None,
    offset: int | None = None,
    limit: int | None = None,
) -> list[Entry]:
    stmt = _apply_card_filters(
        public_entries_stmt(),
        category_id=category_id,
        countries=countries,
        industries=industries,
        audiences=audiences,
        cost_kind=cost_kind,
        updated_days=updated_days,
        today=today,
    ).order_by(Entry.last_verified.desc(), Entry.slug.asc())
    if offset is not None:
        stmt = stmt.offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(session.scalars(stmt))


def count_entries(
    session: Session,
    *,
    category_id: str | None = None,
    countries: Sequence[str] = (),
    industries: Sequence[str] = (),
    audiences: Sequence[str] = (),
    cost_kind: str | None = None,
    updated_days: int | None = None,
    today: date | None = None,
) -> int:
    stmt = _apply_card_filters(
        select(func.count()).select_from(Entry).where(Entry.status.in_(PUBLIC_STATUSES)),
        category_id=category_id,
        countries=countries,
        industries=industries,
        audiences=audiences,
        cost_kind=cost_kind,
        updated_days=updated_days,
        today=today,
    )
    return int(session.scalar(stmt) or 0)


def facet_values(
    session: Session, *, category_id: str | None = None
) -> tuple[list[str], list[str], list[str]]:
    """Unfiltered public values, scoped to a category when one is given."""
    scope = select(Entry.slug).where(Entry.status.in_(PUBLIC_STATUSES))
    if category_id is not None:
        scope = scope.where(Entry.category_id == category_id)
    scope_sub = scope.subquery()
    countries = list(
        session.scalars(
            select(EntryCountry.country_code)
            .where(EntryCountry.entry_slug.in_(select(scope_sub.c.slug)))
            .distinct()
            .order_by(EntryCountry.country_code)
        )
    )
    industries = list(
        session.scalars(
            select(EntryIndustry.industry)
            .where(EntryIndustry.entry_slug.in_(select(scope_sub.c.slug)))
            .distinct()
            .order_by(EntryIndustry.industry)
        )
    )
    audiences = list(
        session.scalars(
            select(EntryAudience.audience)
            .where(EntryAudience.entry_slug.in_(select(scope_sub.c.slug)))
            .distinct()
            .order_by(EntryAudience.audience)
        )
    )
    return countries, industries, audiences


def list_entries_for_country(session: Session, code: str) -> list[Entry]:
    stmt = (
        public_entries_stmt()
        .where(
            Entry.slug.in_(
                select(EntryCountry.entry_slug).where(EntryCountry.country_code == code)
            )
        )
        .order_by(Entry.last_verified.desc(), Entry.slug.asc())
    )
    return list(session.scalars(stmt))


def entries_by_slugs(session: Session, slugs: Iterable[str]) -> dict[str, Entry]:
    slugs = list(dict.fromkeys(slugs))
    if not slugs:
        return {}
    stmt = public_entries_stmt().where(Entry.slug.in_(slugs))
    return {entry.slug: entry for entry in session.scalars(stmt)}


def get_path(session: Session, slug: str) -> PathModel | None:
    step_entry = selectinload(PathModel.steps).selectinload(PathStep.entry)
    return session.scalar(
        select(PathModel)
        .where(PathModel.slug == slug)
        .options(
            step_entry,
            step_entry.selectinload(Entry.category),
            step_entry.selectinload(Entry.country_links),
            step_entry.selectinload(Entry.industry_links),
            step_entry.selectinload(Entry.audience_links),
        )
    )


def list_paths(session: Session) -> list[PathModel]:
    return list(session.scalars(select(PathModel).order_by(PathModel.position, PathModel.slug)))


def list_providers(
    session: Session,
    *,
    country: str | None = None,
    service: str | None = None,
) -> list[Provider]:
    stmt = select(Provider).options(
        selectinload(Provider.country_links), selectinload(Provider.service_links)
    )
    if country:
        stmt = stmt.where(
            Provider.id.in_(
                select(ProviderCountry.provider_id).where(
                    ProviderCountry.country_code == country
                )
            )
        )
    if service:
        stmt = stmt.where(
            Provider.id.in_(
                select(ProviderService.provider_id).where(ProviderService.service == service)
            )
        )
    stmt = stmt.order_by(Provider.position, Provider.id)
    return list(session.scalars(stmt))


def provider_facets(session: Session) -> tuple[list[str], list[str]]:
    countries = list(
        session.scalars(
            select(ProviderCountry.country_code)
            .distinct()
            .order_by(ProviderCountry.country_code)
        )
    )
    services = list(
        session.scalars(
            select(ProviderService.service).distinct().order_by(ProviderService.service)
        )
    )
    return countries, services


def sources_page(
    session: Session, *, entry_slug: str | None, offset: int, limit: int
) -> tuple[list[tuple[Source, str]], int]:
    base = (
        select(Source, Entry.title)
        .join(Entry, Entry.slug == Source.entry_slug)
        .where(Entry.status.in_(PUBLIC_STATUSES))
    )
    count_stmt = (
        select(func.count())
        .select_from(Source)
        .join(Entry, Entry.slug == Source.entry_slug)
        .where(Entry.status.in_(PUBLIC_STATUSES))
    )
    if entry_slug is not None:
        base = base.where(Source.entry_slug == entry_slug)
        count_stmt = count_stmt.where(Source.entry_slug == entry_slug)
    total = int(session.scalar(count_stmt) or 0)
    rows = list(
        session.execute(
            base.order_by(Source.entry_slug, Source.position, Source.id).offset(offset).limit(limit)
        )
    )
    return [(row[0], row[1]) for row in rows], total


def count_sources(session: Session) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(Source)
            .join(Entry, Entry.slug == Source.entry_slug)
            .where(Entry.status.in_(PUBLIC_STATUSES))
        )
        or 0
    )


def changelogs_page(
    session: Session,
    *,
    entry_slug: str | None,
    start: date | None,
    end: date | None,
    offset: int,
    limit: int,
) -> tuple[list[tuple[Changelog, str]], int]:
    base = select(Changelog, Entry.title).join(Entry, Entry.slug == Changelog.entry_slug).where(
        Entry.status.in_(PUBLIC_STATUSES)
    )
    count_stmt = (
        select(func.count())
        .select_from(Changelog)
        .join(Entry, Entry.slug == Changelog.entry_slug)
        .where(Entry.status.in_(PUBLIC_STATUSES))
    )
    if entry_slug is not None:
        base = base.where(Changelog.entry_slug == entry_slug)
        count_stmt = count_stmt.where(Changelog.entry_slug == entry_slug)
    if start is not None:
        base = base.where(Changelog.date >= start)
        count_stmt = count_stmt.where(Changelog.date >= start)
    if end is not None:
        base = base.where(Changelog.date <= end)
        count_stmt = count_stmt.where(Changelog.date <= end)
    total = int(session.scalar(count_stmt) or 0)
    rows = list(
        session.execute(
            base.order_by(Changelog.date.desc(), Changelog.id.desc()).offset(offset).limit(limit)
        )
    )
    return [(row[0], row[1]) for row in rows], total


def count_changelogs(session: Session) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(Changelog)
            .join(Entry, Entry.slug == Changelog.entry_slug)
            .where(Entry.status.in_(PUBLIC_STATUSES))
        )
        or 0
    )


def count_public_entries(session: Session) -> int:
    return int(
        session.scalar(
            select(func.count()).select_from(Entry).where(Entry.status.in_(PUBLIC_STATUSES))
        )
        or 0
    )


def search_candidates(
    session: Session,
    tokens: Sequence[str],
    *,
    category_id: str | None = None,
    countries: Sequence[str] = (),
    industries: Sequence[str] = (),
    audiences: Sequence[str] = (),
    cost_kind: str | None = None,
    updated_days: int | None = None,
    today: date | None = None,
) -> list[Entry]:
    """Rows matching every token and optional card filters, with steps & sources preloaded."""
    stmt = _apply_card_filters(
        public_entries_stmt().options(
            selectinload(Entry.steps),
            selectinload(Entry.sources),
        ),
        category_id=category_id,
        countries=countries,
        industries=industries,
        audiences=audiences,
        cost_kind=cost_kind,
        updated_days=updated_days,
        today=today,
    )
    for token in tokens:
        stmt = stmt.where(Entry.search_text.contains(token, autoescape=True))
    return list(session.scalars(stmt))


def find_entry_by_slug_any_status(session: Session, slug: str) -> Entry | None:
    return session.get(Entry, slug)
