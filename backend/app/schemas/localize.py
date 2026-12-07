"""Schemas for the content-localization endpoint (POST /api/v1/localize)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LocalizeLang = Literal["en", "fr", "pt"]
LocalizeFormat = Literal["page", "social", "whatsapp"]
LocalizeCountry = Literal["NG", "GH", "KE", "TZ", "UG", "ZA", "AO", "MZ", "CV", "GW", "ST"]


class LocalizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    country: LocalizeCountry
    lang: LocalizeLang
    format: LocalizeFormat
    source: str = Field(default="", max_length=3000)
    draft: str = Field(default="", max_length=4000)


class LocalizeFlag(BaseModel):
    phrase: str
    why: str
    suggest: str


class LocalizeResult(BaseModel):
    mode: Literal["ai"] = "ai"
    title: str
    body: str
    flags: list[LocalizeFlag]
