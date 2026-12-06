"""Pydantic schemas for the Decision Assistant endpoint."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .dto import CountryOut

DecisionMode = Literal["single", "compare", "checklist"]
DecisionStatus = Literal[
    "answered",
    "needs_clarification",
    "retrieval_only",
    "insufficient_evidence",
]
DegradedReason = Literal[
    "missing_api_key",
    "llm_timeout",
    "llm_upstream_error",
    "invalid_model_output",
    "citation_validation_failed",
]
ConditionSource = Literal["user", "rule"]
PublicReviewState = Literal["current", "due", "expired"]
ChecklistRequirementType = Literal["official_required", "conditional", "recommended_verify"]
ComparisonCellStatus = Literal[
    "supported",
    "insufficient_data",
    "unverified_source",
    "due_review",
]
ComparisonDimension = Literal[
    "适用范围",
    "装运前事项",
    "单证",
    "费用/周期",
    "待核实项",
]

COMPARISON_DIMENSIONS: tuple[ComparisonDimension, ...] = (
    "适用范围",
    "装运前事项",
    "单证",
    "费用/周期",
    "待核实项",
)

_ISO2_RE = re.compile(r"^[A-Z]{2}$")


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _normalize_optional_iso2(value: str | None) -> str | None:
    cleaned = _clean_optional_text(value)
    if cleaned is None:
        return None
    upper = cleaned.upper()
    if not _ISO2_RE.match(upper):
        raise ValueError("国别代码必须为 2 位大写英文字母（ISO 3166-1 alpha-2）")
    return upper


class DecisionConditionsInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    destination_country: str | None = None
    compare_countries: list[str] = Field(default_factory=list)
    transit_port: str | None = None
    origin_country: str | None = None
    product: str | None = None
    shipment_stage: str | None = None
    hs_code: str | None = None
    certificate_status: str | None = None

    @field_validator("destination_country", "origin_country", mode="before")
    @classmethod
    def _validate_iso2(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("国别代码必须为字符串")
        return _normalize_optional_iso2(value)

    @field_validator("compare_countries", mode="before")
    @classmethod
    def _validate_compare_countries(cls, value: object) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("compare_countries 必须为列表")
        normalized: list[str] = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError("compare_countries 每项必须为 2 位国别代码字符串")
            upper = item.strip().upper()
            if not _ISO2_RE.match(upper):
                raise ValueError("compare_countries 每项必须为 2 位大写英文字母（ISO 3166-1 alpha-2）")
            normalized.append(upper)
        if normalized and (len(normalized) != 2 or normalized[0] == normalized[1]):
            raise ValueError("compare_countries 为非空时必须包含 2 个不同的 2 位国别代码")
        return normalized

    @field_validator(
        "transit_port",
        "product",
        "shipment_stage",
        "hs_code",
        "certificate_status",
        mode="before",
    )
    @classmethod
    def _strip_optional_strings(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("条件字段必须为字符串")
        return _clean_optional_text(value)


DecisionConditions = DecisionConditionsInput


class DecisionAssistantRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    mode: DecisionMode = "single"
    question: str
    conditions: DecisionConditionsInput = Field(default_factory=DecisionConditionsInput)

    @field_validator("question", mode="before")
    @classmethod
    def _validate_question(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("问题必须为字符串")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("问题不能为空")
        return cleaned

    @field_validator("conditions", mode="before")
    @classmethod
    def _coerce_none_conditions(cls, value: object) -> object:
        if value is None:
            return {}
        return value


class KnownConditionItem(BaseModel):
    key: str
    label: str
    value: str
    source: ConditionSource


class ApplicabilityScope(BaseModel):
    summary: str
    countries: list[CountryOut] = Field(default_factory=list)
    transit_notes: list[str] = Field(default_factory=list)
    review_warnings: list[str] = Field(default_factory=list)
    source_limitations: list[str] = Field(default_factory=list)
    boundaries: list[str] = Field(default_factory=list)


class DecisionCitation(BaseModel):
    entry_slug: str
    entry_title: str
    country_code: str
    source_id: int
    publisher: str
    title: str
    quote: str
    url: str
    published_at: date | None
    last_verified: date
    effective_from: date | None
    review_state: PublicReviewState
    unverified_source_note: str | None = None


class DecisionFact(BaseModel):
    statement: str
    country_code: str
    review_warning: str | None = None
    citations: list[DecisionCitation] = Field(default_factory=list)


class OpenQuestion(BaseModel):
    key: str
    question: str
    why_it_matters: str


class ChecklistItem(BaseModel):
    order: int
    action: str
    owner: str
    evidence_needed: str
    blocks_next_step: str
    requirement_type: ChecklistRequirementType
    country_code: str
    citations: list[DecisionCitation] = Field(default_factory=list)


class ComparisonCell(BaseModel):
    country_code: str
    country_name: str
    summary: str
    status: ComparisonCellStatus
    citations: list[DecisionCitation] = Field(default_factory=list)


class ComparisonRow(BaseModel):
    dimension: ComparisonDimension
    cells: list[ComparisonCell] = Field(default_factory=list)


class DecisionMeta(BaseModel):
    request_id: str
    candidate_count: int
    llm_used: bool
    disclaimer: str


class DecisionAssistantData(BaseModel):
    mode: DecisionMode
    status: DecisionStatus
    degraded_reason: DegradedReason | None = None
    headline_recommendation: str
    known_conditions: list[KnownConditionItem] = Field(default_factory=list)
    applicability_scope: ApplicabilityScope
    facts: list[DecisionFact] = Field(default_factory=list)
    open_questions: list[OpenQuestion] = Field(default_factory=list, max_length=2)
    checklist: list[ChecklistItem] = Field(default_factory=list)
    comparison_rows: list[ComparisonRow] = Field(default_factory=list)
    meta: DecisionMeta

    @model_validator(mode="after")
    def _validate_mode_invariants(self) -> DecisionAssistantData:
        if self.mode != "compare" and self.comparison_rows:
            raise ValueError("非 compare 模式下 comparison_rows 必须为空")
        return self


DecisionAssistantResponse = DecisionAssistantData
