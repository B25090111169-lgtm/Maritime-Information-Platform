"""Pydantic DTOs. ORM models never leave the API boundary."""

from __future__ import annotations

from datetime import date, datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

ReviewState = Literal["current", "due", "expired", "draft"]
EntryStatus = Literal["draft", "published", "expired"]
CostKind = Literal["free", "paid", "unknown"]
ChangeType = Literal["created", "updated", "verified", "expired"]


class CategoryRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    slug: str
    name: str


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    slug: str
    name: str
    parent_id: str | None = None
    order: int


class CountryOut(BaseModel):
    code: str
    name: str


class PathSummary(BaseModel):
    slug: str
    title: str
    summary: str


class EntryCard(BaseModel):
    slug: str
    title: str
    category: CategoryRef
    countries: list[str]
    industries: list[str]
    audience: list[str]
    summary: str
    cost: str | None
    cost_kind: CostKind
    duration: str | None
    last_verified: date
    review_due_date: date
    status: EntryStatus
    review_state: ReviewState


class StepOut(BaseModel):
    order: int
    title: str
    detail: str


class SourceRecord(BaseModel):
    id: int
    entry_slug: str
    publisher: str
    title: str
    url: str
    published_at: date | None
    quote: str


class SourceRecordWithEntry(SourceRecord):
    entry_title: str


class EntryDetail(EntryCard):
    scope: str
    body_md: str
    steps: list[StepOut]
    pitfalls: list[str]
    effective_from: date | None
    review_cycle_days: int
    sources: list[SourceRecord]
    related_entries: list[EntryCard]


class ChangeRecord(BaseModel):
    id: int
    entry_slug: str
    entry_title: str
    date: date
    change_type: ChangeType
    before: str | None
    after: str
    editor: str


class Facets(BaseModel):
    countries: list[str]
    industries: list[str]
    audiences: list[str]


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class EntryListData(Page[EntryCard]):
    facets: Facets


class ExcerptSegment(BaseModel):
    text: str
    matched: bool


class SearchHit(BaseModel):
    entry: EntryCard
    excerpt: list[ExcerptSegment]


class SearchData(Page[SearchHit]):
    facets: Facets
    q: str


class CountrySection(BaseModel):
    key: Literal["access", "tax", "logistics", "payment"]
    title: str
    entries: list[EntryCard]


class CountryData(BaseModel):
    code: str
    name: str
    sections: list[CountrySection]


class PathStepOut(BaseModel):
    order: int
    note: str
    entry: EntryCard


class PathData(BaseModel):
    slug: str
    title: str
    summary: str
    steps: list[PathStepOut]


class ProviderOut(BaseModel):
    id: str
    name: str
    type: str
    countries: list[str]
    services: list[str]
    pricing_model: str
    website: str
    verified_at: date
    is_sponsor: bool


class ProviderFacets(BaseModel):
    countries: list[str]
    services: list[str]


class ProviderData(BaseModel):
    items: list[ProviderOut]
    facets: ProviderFacets


class HomeData(BaseModel):
    categories: list[CategoryOut]
    featured_paths: list[PathSummary]
    recent_changes: list[ChangeRecord]
    latest_entries: list[EntryCard]


class CatalogData(BaseModel):
    categories: list[CategoryOut]
    countries: list[CountryOut]
    paths: list[PathSummary]


class StatsData(BaseModel):
    public_entry_count: int
    source_count: int
    changelog_count: int


class SubmissionCreated(BaseModel):
    id: str
    status: Literal["pending", "accepted", "rejected"]
    created_at: datetime


class Envelope(BaseModel, Generic[T]):
    data: T


class ErrorBody(BaseModel):
    code: str
    message: str
    fields: dict[str, str] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    error: ErrorBody
