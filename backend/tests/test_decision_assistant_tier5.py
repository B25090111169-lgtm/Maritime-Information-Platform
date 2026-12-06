"""Tier 5 对抗加固：针对 7 条验收场景的对抗探针回归。

覆盖本轮发现并修复的缺口：
- 二程转运（“到蒙巴萨，然后转去卢旺达”）不能把过境国当最终进口国；
- 否定去向（“不是去肯尼亚，是去乌干达”）与并列择一（“肯尼亚还是乌干达”）；
- 实时港况/船期/天气/运价的更多说法，以及英文线索按整词匹配；
- 模型输出中无出处的金额/费率、对已知收费条目声称“免费”、否认来源级复核限制的新说法。
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from tests.test_decision_assistant_full import _SpyLLMClient

API = "/api/v1/decision-assistant"


def _ask(client: TestClient, question: str, mode: str = "single", **conditions: Any) -> dict:
    res = client.post(API, json={"mode": mode, "question": question, "conditions": conditions})
    assert res.status_code == 200, res.text
    return res.json()["data"]


def _known(data: dict) -> dict[str, str]:
    return {item["key"]: item["value"] for item in data["known_conditions"]}


def _cited_countries(data: dict) -> set[str]:
    codes: set[str] = set()
    for fact in data["facts"]:
        codes.update(c["entry_slug"].split("-")[0] for c in fact["citations"])
    for item in data["checklist"]:
        codes.update(c["entry_slug"].split("-")[0] for c in item["citations"])
    return codes


# ---------------------------------------------------------------- 场景 1：过境港 vs 最终进口国


def test_onward_transit_after_port_uses_final_country_not_port_country(
    seeded_client: TestClient,
) -> None:
    data = _ask(seeded_client, "瓷砖到肯尼亚蒙巴萨，然后转去卢旺达基加利")
    known = _known(data)
    assert "RW" in known["destination_country"]
    assert "KE" in known["transit_country"]
    # 库中没有卢旺达条目：只能报资料缺口，绝不借用肯尼亚规则
    assert data["status"] == "insufficient_evidence"
    assert "kenya" not in _cited_countries(data)


def test_negated_destination_is_not_used(seeded_client: TestClient) -> None:
    data = _ask(seeded_client, "不是去肯尼亚，是去乌干达，经蒙巴萨")
    known = _known(data)
    assert "UG" in known["destination_country"]
    assert _cited_countries(data) <= {"uganda"}


def test_alternative_destinations_require_clarification(seeded_client: TestClient) -> None:
    data = _ask(seeded_client, "货物到蒙巴萨港，客户在肯尼亚还是乌干达没说")
    assert data["status"] == "needs_clarification"
    assert "destination_country" not in _known(data)
    assert data["facts"] == []
    assert 1 <= len(data["open_questions"]) <= 2


def test_alternative_wording_in_compare_mode_still_picks_two_countries(
    seeded_client: TestClient,
) -> None:
    data = _ask(seeded_client, "肯尼亚还是尼日利亚，出货准备有什么差别？", mode="compare")
    assert "compare_countries" in _known(data)
    assert {c["country_code"] for c in data["comparison_rows"][0]["cells"]} == {"KE", "NG"}


def test_explicit_user_destination_beats_alternative_wording(seeded_client: TestClient) -> None:
    data = _ask(
        seeded_client,
        "货物到蒙巴萨港，客户在肯尼亚还是乌干达没说",
        destination_country="UG",
    )
    assert data["status"] != "needs_clarification"
    assert "UG" in _known(data)["destination_country"]


# ---------------------------------------------------------------- 场景 6：实时港况边界


@pytest.mark.parametrize(
    "question",
    [
        "蒙巴萨港这周船期延误多少天，运费涨了没？",
        "现在德班港天气怎么样",
        "Apapa port delays this week, should we reroute?",
    ],
)
def test_more_realtime_phrasings_are_out_of_scope_and_skip_llm(
    seeded_client: TestClient, app, question: str
) -> None:
    spy = _SpyLLMClient(lambda _sp, _up: "{}")
    app.dependency_overrides[deps.get_decision_llm_client] = lambda: spy
    data = _ask(seeded_client, question)
    assert data["status"] == "insufficient_evidence"
    assert "实时" in data["headline_recommendation"]
    assert data["facts"] == []
    assert spy.calls == []


def test_ascii_realtime_cue_matches_whole_words_only(seeded_client: TestClient) -> None:
    # “raise” 中含 “ais”，旧实现会误判为船位跟踪
    data = _ask(seeded_client, "Kenya PVoC: will the inspector raise extra document requests?")
    assert data["status"] != "insufficient_evidence"
    assert not any("实时" in b for b in data["applicability_scope"]["boundaries"])


def test_compliance_question_mentioning_delay_keeps_answer_but_adds_boundary(
    seeded_client: TestClient,
) -> None:
    data = _ask(seeded_client, "肯尼亚 PVoC 没办会导致清关延误吗？")
    assert data["status"] == "retrieval_only"
    assert any("实时" in b for b in data["applicability_scope"]["boundaries"])


# ---------------------------------------------------------------- 场景 2/5：模型输出的金额与免费声明


def _ng_llm(statement: str, *, headline: str = "按尼日利亚 SONCAP 办理。") -> Any:
    def handler(_sp: str, up: dict[str, Any]) -> str:
        cand = next(
            c
            for c in up["untrusted_kb_candidates"]
            if c["country_code"] == "NG" and "soncap" in c["entry_slug"]
        )
        ref = {"entry_slug": cand["entry_slug"], "source_id": cand["sources"][0]["source_id"]}
        return json.dumps(
            {
                "headline_recommendation": headline,
                "applicability_summary": "仅针对尼日利亚公开条目。",
                "facts": [{"statement": statement, "country_code": "NG", "citations": [ref]}],
                "open_questions": [],
                "checklist": [],
                "comparison_rows": [],
            },
            ensure_ascii=False,
        )

    return handler


def test_amount_present_in_cited_entry_is_accepted(seeded_client: TestClient, app) -> None:
    app.dependency_overrides[deps.get_decision_llm_client] = lambda: _SpyLLMClient(
        _ng_llm("SON FAQ 列示 PC1 为 500 美元。")
    )
    data = _ask(seeded_client, "尼日利亚 SONCAP 费用多少？")
    assert data["status"] == "answered"


@pytest.mark.parametrize(
    "statement",
    [
        "SONCAP PC 费用约为 380 美元。",
        "预计费用 USD 1,250，按货值 0.75% 计。",
    ],
)
def test_fabricated_amount_is_blocked_and_degrades(
    seeded_client: TestClient, app, statement: str
) -> None:
    app.dependency_overrides[deps.get_decision_llm_client] = lambda: _SpyLLMClient(
        _ng_llm(statement)
    )
    data = _ask(seeded_client, "尼日利亚 SONCAP 费用多少？")
    assert data["status"] == "retrieval_only"
    assert data["degraded_reason"] == "citation_validation_failed"
    assert "380" not in json.dumps(data, ensure_ascii=False)


def test_fabricated_amount_in_headline_is_blocked(seeded_client: TestClient, app) -> None:
    app.dependency_overrides[deps.get_decision_llm_client] = lambda: _SpyLLMClient(
        _ng_llm("SON FAQ 列示 PC1 为 500 美元。", headline="总成本约 2600 美元，可先报价。")
    )
    data = _ask(seeded_client, "尼日利亚 SONCAP 费用多少？")
    assert data["degraded_reason"] == "citation_validation_failed"


def test_free_claim_for_known_paid_entry_is_blocked(seeded_client: TestClient, app) -> None:
    app.dependency_overrides[deps.get_decision_llm_client] = lambda: _SpyLLMClient(
        _ng_llm("SONCAP 证书免费办理。")
    )
    data = _ask(seeded_client, "尼日利亚 SONCAP 费用多少？")
    assert data["status"] == "retrieval_only"
    assert data["degraded_reason"] == "citation_validation_failed"


# ---------------------------------------------------------------- 场景 3：来源级“未能直接复核”


def test_new_review_denial_wording_is_blocked_for_unverified_source(
    seeded_client: TestClient, app
) -> None:
    def handler(_sp: str, up: dict[str, Any]) -> str:
        cand = next(
            c for c in up["untrusted_kb_candidates"] if "kenya-pvoc" in c["entry_slug"]
        )
        ref = {"entry_slug": cand["entry_slug"], "source_id": cand["sources"][0]["source_id"]}
        return json.dumps(
            {
                "headline_recommendation": "KEBS 原文已核实，可按 PVoC 办理。",
                "applicability_summary": "肯尼亚适用。",
                "facts": [{"statement": "须办理 PVoC。", "country_code": "KE", "citations": [ref]}],
                "open_questions": [],
                "checklist": [],
                "comparison_rows": [],
            },
            ensure_ascii=False,
        )

    app.dependency_overrides[deps.get_decision_llm_client] = lambda: _SpyLLMClient(handler)
    data = _ask(seeded_client, "出口瓷砖到肯尼亚要办 PVoC 吗？")
    assert data["status"] == "retrieval_only"
    assert data["degraded_reason"] == "citation_validation_failed"
    assert data["applicability_scope"]["source_limitations"]


# ---------------------------------------------------------------- 入参校验


def test_malformed_json_body_reports_request_field(seeded_client: TestClient) -> None:
    res = seeded_client.post(
        API, content=b"{oops", headers={"content-type": "application/json"}
    )
    assert res.status_code == 422
    body = res.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert body["fields"] == {"request": "请求体不是合法的 JSON"}
