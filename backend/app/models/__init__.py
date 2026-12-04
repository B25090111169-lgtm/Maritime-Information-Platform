"""ORM models. Public API and database both use snake_case."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import JSON


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    parent_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    entries: Mapped[list["Entry"]] = relationship(back_populates="category")

    __table_args__ = (Index("ix_categories_sort_order", "sort_order"),)


class Country(Base):
    __tablename__ = "countries"

    code: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)


class Entry(Base):
    __tablename__ = "entries"

    slug: Mapped[str] = mapped_column(String(160), primary_key=True)
    category_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    body_md: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    cost: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost_kind: Mapped[str] = mapped_column(String(10), nullable=False, default="unknown")
    duration: Mapped[str | None] = mapped_column(Text, nullable=True)
    pitfalls: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_verified: Mapped[date] = mapped_column(Date, nullable=False)
    review_cycle_days: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    search_text: Mapped[str] = mapped_column(Text, nullable=False, default="")

    category: Mapped[Category] = relationship(back_populates="entries")
    country_links: Mapped[list["EntryCountry"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", order_by="EntryCountry.position"
    )
    industry_links: Mapped[list["EntryIndustry"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", order_by="EntryIndustry.position"
    )
    audience_links: Mapped[list["EntryAudience"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", order_by="EntryAudience.position"
    )
    steps: Mapped[list["EntryStep"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", order_by="EntryStep.sort_order"
    )
    sources: Mapped[list["Source"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", order_by="Source.position"
    )
    relations: Mapped[list["EntryRelation"]] = relationship(
        back_populates="entry",
        cascade="all, delete-orphan",
        order_by="EntryRelation.position",
        foreign_keys="EntryRelation.entry_slug",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','published','expired')", name="ck_entries_status"
        ),
        CheckConstraint(
            "cost_kind IN ('free','paid','unknown')", name="ck_entries_cost_kind"
        ),
        CheckConstraint("review_cycle_days > 0", name="ck_entries_review_cycle_positive"),
        Index("ix_entries_category_status", "category_id", "status"),
        Index("ix_entries_status_last_verified", "status", "last_verified"),
    )


class EntryCountry(Base):
    __tablename__ = "entry_countries"

    entry_slug: Mapped[str] = mapped_column(
        String(160), ForeignKey("entries.slug", ondelete="CASCADE"), primary_key=True
    )
    country_code: Mapped[str] = mapped_column(
        String(2), ForeignKey("countries.code", ondelete="RESTRICT"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    entry: Mapped[Entry] = relationship(back_populates="country_links")

    __table_args__ = (Index("ix_entry_countries_country", "country_code"),)


class EntryIndustry(Base):
    __tablename__ = "entry_industries"

    entry_slug: Mapped[str] = mapped_column(
        String(160), ForeignKey("entries.slug", ondelete="CASCADE"), primary_key=True
    )
    industry: Mapped[str] = mapped_column(String(120), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    entry: Mapped[Entry] = relationship(back_populates="industry_links")

    __table_args__ = (Index("ix_entry_industries_industry", "industry"),)


class EntryAudience(Base):
    __tablename__ = "entry_audiences"

    entry_slug: Mapped[str] = mapped_column(
        String(160), ForeignKey("entries.slug", ondelete="CASCADE"), primary_key=True
    )
    audience: Mapped[str] = mapped_column(String(120), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    entry: Mapped[Entry] = relationship(back_populates="audience_links")

    __table_args__ = (Index("ix_entry_audiences_audience", "audience"),)


class EntryStep(Base):
    __tablename__ = "entry_steps"

    entry_slug: Mapped[str] = mapped_column(
        String(160), ForeignKey("entries.slug", ondelete="CASCADE"), primary_key=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)

    entry: Mapped[Entry] = relationship(back_populates="steps")


class EntryRelation(Base):
    __tablename__ = "entry_relations"

    entry_slug: Mapped[str] = mapped_column(
        String(160), ForeignKey("entries.slug", ondelete="CASCADE"), primary_key=True
    )
    related_slug: Mapped[str] = mapped_column(
        String(160), ForeignKey("entries.slug", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    entry: Mapped[Entry] = relationship(
        back_populates="relations", foreign_keys=[entry_slug]
    )

    __table_args__ = (Index("ix_entry_relations_related", "related_slug"),)


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entry_slug: Mapped[str] = mapped_column(
        String(160), ForeignKey("entries.slug", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    publisher: Mapped[str] = mapped_column(String(300), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    quote: Mapped[str] = mapped_column(Text, nullable=False)

    entry: Mapped[Entry] = relationship(back_populates="sources")

    __table_args__ = (
        UniqueConstraint("entry_slug", "position", name="uq_sources_entry_position"),
        Index("ix_sources_entry_slug", "entry_slug"),
    )


class Path(Base):
    __tablename__ = "paths"

    slug: Mapped[str] = mapped_column(String(160), primary_key=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    steps: Mapped[list["PathStep"]] = relationship(
        back_populates="path", cascade="all, delete-orphan", order_by="PathStep.sort_order"
    )


class PathStep(Base):
    __tablename__ = "path_steps"

    path_slug: Mapped[str] = mapped_column(
        String(160), ForeignKey("paths.slug", ondelete="CASCADE"), primary_key=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, primary_key=True)
    entry_slug: Mapped[str] = mapped_column(
        String(160), ForeignKey("entries.slug", ondelete="RESTRICT"), nullable=False
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)

    path: Mapped[Path] = relationship(back_populates="steps")
    entry: Mapped["Entry"] = relationship(viewonly=True)

    __table_args__ = (Index("ix_path_steps_entry", "entry_slug"),)


class Provider(Base):
    __tablename__ = "providers"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(String(300), nullable=False)
    pricing_model: Mapped[str] = mapped_column(String(300), nullable=False)
    website: Mapped[str] = mapped_column(Text, nullable=False)
    verified_at: Mapped[date] = mapped_column(Date, nullable=False)
    is_sponsor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    country_links: Mapped[list["ProviderCountry"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan", order_by="ProviderCountry.position"
    )
    service_links: Mapped[list["ProviderService"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan", order_by="ProviderService.position"
    )


class ProviderCountry(Base):
    __tablename__ = "provider_countries"

    provider_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("providers.id", ondelete="CASCADE"), primary_key=True
    )
    country_code: Mapped[str] = mapped_column(
        String(2), ForeignKey("countries.code", ondelete="RESTRICT"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    provider: Mapped[Provider] = relationship(back_populates="country_links")

    __table_args__ = (Index("ix_provider_countries_country", "country_code"),)


class ProviderService(Base):
    __tablename__ = "provider_services"

    provider_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("providers.id", ondelete="CASCADE"), primary_key=True
    )
    service: Mapped[str] = mapped_column(String(200), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    provider: Mapped[Provider] = relationship(back_populates="service_links")

    __table_args__ = (Index("ix_provider_services_service", "service"),)


class Changelog(Base):
    __tablename__ = "changelogs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    import_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    entry_slug: Mapped[str] = mapped_column(
        String(160), ForeignKey("entries.slug", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    change_type: Mapped[str] = mapped_column(String(20), nullable=False)
    before: Mapped[str | None] = mapped_column(Text, nullable=True)
    after: Mapped[str] = mapped_column(Text, nullable=False)
    editor: Mapped[str] = mapped_column(String(200), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "change_type IN ('created','updated','verified','expired')",
            name="ck_changelogs_type",
        ),
        Index("ix_changelogs_date", "date"),
        Index("ix_changelogs_entry", "entry_slug"),
    )


class Submission(Base):
    __tablename__ = "submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    entry_slug: Mapped[str | None] = mapped_column(
        String(160), ForeignKey("entries.slug", ondelete="SET NULL"), nullable=True
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    suggestion: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        CheckConstraint("type IN ('correction','entry')", name="ck_submissions_type"),
        CheckConstraint(
            "status IN ('pending','accepted','rejected')", name="ck_submissions_status"
        ),
        Index("ix_submissions_status_created", "status", "created_at"),
        Index("ix_submissions_entry", "entry_slug"),
    )
