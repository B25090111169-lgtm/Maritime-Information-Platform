"""POST /api/v1/localize: 503 without LLM, validated rewrite with a fake LLM."""

from __future__ import annotations

import json

from app.api import deps
from app.services.decision_llm import DecisionLLMTimeoutError


class FakeLLM:
    def __init__(self, reply: str | Exception) -> None:
        self.reply = reply
        self.calls: list[dict] = []

    def generate(self, *, system_prompt: str, user_payload: dict) -> str:
        self.calls.append({"system": system_prompt, "payload": user_payload})
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


BODY = {"country": "AO", "lang": "pt", "format": "page", "source": "全球第一品牌瓷砖，价格最低", "draft": "Azulejos"}


def test_localize_disabled_without_llm(client, app):
    app.dependency_overrides[deps.get_decision_llm_client] = lambda: None
    res = client.post("/api/v1/localize", json=BODY)
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "LOCALIZE_AI_DISABLED"


def test_localize_returns_rewrite(client, app):
    fake = FakeLLM(
        json.dumps(
            {
                "title": "Azulejos cerâmicos",
                "body": "Texto final",
                "flags": [
                    {"phrase": "全球第一", "why": "绝对化", "suggest": "删去"},
                    {"phrase": "", "why": "x", "suggest": "y"},
                    "bad",
                ],
            },
            ensure_ascii=False,
        )
    )
    app.dependency_overrides[deps.get_decision_llm_client] = lambda: fake
    res = client.post("/api/v1/localize", json=BODY)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["mode"] == "ai"
    assert data["title"] == "Azulejos cerâmicos"
    assert data["flags"] == [{"phrase": "全球第一", "why": "绝对化", "suggest": "删去"}]
    assert fake.calls[0]["payload"]["target_country"] == "Angola"
    assert fake.calls[0]["payload"]["chinese_source"] == BODY["source"]


def test_localize_bad_model_output_is_502(client, app):
    app.dependency_overrides[deps.get_decision_llm_client] = lambda: FakeLLM("not json")
    res = client.post("/api/v1/localize", json=BODY)
    assert res.status_code == 502
    assert res.json()["error"]["code"] == "LOCALIZE_AI_FAILED"


def test_localize_timeout_is_502(client, app):
    app.dependency_overrides[deps.get_decision_llm_client] = lambda: FakeLLM(DecisionLLMTimeoutError("t"))
    res = client.post("/api/v1/localize", json=BODY)
    assert res.status_code == 502


def test_localize_validates_input(client, app):
    app.dependency_overrides[deps.get_decision_llm_client] = lambda: FakeLLM("{}")
    assert client.post("/api/v1/localize", json={**BODY, "country": "FR"}).status_code == 422
    assert client.post("/api/v1/localize", json={**BODY, "source": "", "draft": ""}).status_code == 422
    assert client.post("/api/v1/localize", json={**BODY, "source": "x" * 3001}).status_code == 422
