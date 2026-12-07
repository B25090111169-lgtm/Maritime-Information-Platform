"""Content localization: rewrite a Chinese product description into a target-market
language with an OpenAI-compatible LLM. No LLM configured → the endpoint answers 503
and the static site keeps its in-browser template draft."""

from __future__ import annotations

import json
from typing import Any

from ..schemas.localize import LocalizeFlag, LocalizeRequest, LocalizeResult
from .decision_llm import DecisionLLMClient

COUNTRY_NAMES = {
    "NG": "Nigeria",
    "GH": "Ghana",
    "KE": "Kenya",
    "TZ": "Tanzania",
    "UG": "Uganda",
    "ZA": "South Africa",
    "AO": "Angola",
    "MZ": "Mozambique",
    "CV": "Cabo Verde",
    "GW": "Guinea-Bissau",
    "ST": "Sao Tome and Principe",
}
LANG_NAMES = {"en": "English", "fr": "French", "pt": "Portuguese (African/European usage)"}
FORMAT_GUIDE = {
    "page": "a B2B product page: title, short intro, 'why choose us' bullets, specifications, certification line, call to action. 120-250 words.",
    "social": "one social media post (Facebook/LinkedIn): hook line, 3-4 check-mark bullets, call to action, 3 hashtags. Under 90 words.",
    "whatsapp": "one WhatsApp message to a trade buyer: 2-4 short sentences, friendly but professional, ends with a clear ask. Under 60 words.",
}

SYSTEM_PROMPT = """You localize Chinese building-materials marketing copy for buyers in an African market.
Rules:
- Write only in the target language. Keep numbers, sizes, standards and units exactly as given; never invent certifications, prices, rankings or guarantees.
- Drop or soften claims that do not travel: absolute rankings ("No.1 in the world"), "cheapest" (reads as low quality; use competitive), blanket 100% guarantees, promises to guarantee customs clearance (say we help prepare documents), Chinese-only cultural concepts, domestic e-commerce slang.
- Use the register buyers in that country expect. Portuguese: formal (Exmo./Exma. for letters). French: vous. English: plain, direct.
- Keep bracketed placeholders like [your company] if the input has no real value.
Return JSON: {"title": str, "body": str, "flags": [{"phrase": original Chinese or draft phrase, "why": reason in Simplified Chinese, "suggest": how it was changed, in Simplified Chinese}]}. At most 8 flags."""


class LocalizeOutputError(Exception):
    """The model returned something we cannot show."""


def _clean(text: Any, limit: int) -> str:
    if not isinstance(text, str):
        raise LocalizeOutputError("field must be a string")
    value = text.strip()
    if not value:
        raise LocalizeOutputError("empty field")
    return value[:limit]


def run_localize(payload: LocalizeRequest, llm_client: DecisionLLMClient) -> LocalizeResult:
    user_payload = {
        "target_country": COUNTRY_NAMES[payload.country],
        "target_language": LANG_NAMES[payload.lang],
        "format": FORMAT_GUIDE[payload.format],
        "chinese_source": payload.source,
        "template_draft": payload.draft,
    }
    raw = llm_client.generate(system_prompt=SYSTEM_PROMPT, user_payload=user_payload)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LocalizeOutputError("model output is not JSON") from exc
    if not isinstance(data, dict):
        raise LocalizeOutputError("model output must be an object")
    flags: list[LocalizeFlag] = []
    for item in data.get("flags") or []:
        if not isinstance(item, dict):
            continue
        try:
            flags.append(
                LocalizeFlag(
                    phrase=_clean(item.get("phrase"), 120),
                    why=_clean(item.get("why"), 200),
                    suggest=_clean(item.get("suggest"), 200),
                )
            )
        except LocalizeOutputError:
            continue
        if len(flags) >= 8:
            break
    return LocalizeResult(
        title=_clean(data.get("title"), 200),
        body=_clean(data.get("body"), 4000),
        flags=flags,
    )
