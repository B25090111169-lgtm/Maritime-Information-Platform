"""Conversational decision agent: ledger, signed state, tools, loop and route.

The agent only replaces Stage 2, so these tests focus on candidate selection,
budget enforcement and failure containment; the answer-shaping guardrails are
exercised through the same Stage 5 code the single-shot endpoint uses.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api import deps
from app.core.clock import FixedClock
from app.core.config import Settings
from app.main import create_app
from app.models import Category, Country, Entry, EntryCountry, EntryStep, Source
from app.repositories import content as repo
from app.schemas.decision_agent import DecisionAgentRequest
from app.schemas.decision_assistant import DecisionConditionsInput
from app.services import content as content_service
from app.services.agent import state as state_mod
from app.services.agent.ledger import Ledger
from app.services.agent.loop import run_decision_agent
from app.services.agent.tools import get_entry, search_entries
from app.services.decision_assistant import (
    _RANKING_FORBIDDEN_PHRASES,
    _SHIPMENT_CLEARANCE_PHRASES,
)
from app.services.decision_extraction import extract_context
from app.services.decision_retrieval import retrieve_for_country
from app.services.normalize import build_search_text

CLOCK = FixedClock(date(2026, 11, 30))
KE_PVOC = "kenya-pvoc-building-materials"


def _settings(db_url: str, **overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "database_url": db_url,
        "decision_agent_enabled": True,
        "agent_state_secret": "unit-test-secret",
        "decision_llm_base_url": "https://llm.invalid/v1",
        "decision_llm_api_key": "test-key",
    }
    base.update(overrides)
    return Settings(**base)


def _plan_call_tool(country: str = "KE", probes: list[str] | None = None) -> str:
    return json.dumps(
        {
            "action": "call_tool",
            "tool": "search_entries",
            "args": {"country": country, "probes": probes or ["PVoC", "建材"]},
        }
    )


_PLAN_FINALIZE = json.dumps({"action": "finalize"})


def _answer_for(user_payload: dict[str, Any], *, statement: str | None = None) -> str:
    """Build a schema-valid Stage 4 answer that cites a real candidate source."""
    for cand in user_payload["untrusted_kb_candidates"]:
        if cand["review_state"] in ("current", "due") and cand["sources"]:
            ref = {
                "entry_slug": cand["entry_slug"],
                "source_id": cand["sources"][0]["source_id"],
            }
            return json.dumps(
                {
                    "headline_recommendation": "请对照下方官方原文逐项核实后再推进出货。",
                    "applicability_summary": "依据知识库内该国已公开条目的原文整理。",
                    "facts": [
                        {
                            "statement": statement
                            or f"条目《{cand['entry_title']}》列明了该国的装运前合规要求，费用以官方来源为准。",
                            "country_code": cand["country_code"],
                            "citations": [ref],
                        }
                    ],
                    "open_questions": [],
                    "checklist": [],
                    "comparison_rows": [],
                },
                ensure_ascii=False,
            )
    raise AssertionError("no usable candidate in finalize payload")


class FakeLLM:
    """Planner responses come from a script; finalize answers are synthesised.

    Distinguishing the two call sites by payload shape keeps the scripts short
    and makes over-calling visible through ``plan_calls`` / ``answer_calls``.
    """

    def __init__(
        self,
        plans: list[str] | None = None,
        *,
        answer: str | None = None,
        answer_statement: str | None = None,
    ) -> None:
        self.plans = list(plans or [])
        self.answer = answer
        self.answer_statement = answer_statement
        self.plan_calls = 0
        self.answer_calls = 0
        self.payloads: list[dict[str, Any]] = []

    def generate(self, *, system_prompt: str, user_payload: dict[str, Any]) -> str:
        self.payloads.append(user_payload)
        if "available_tools" in user_payload:
            self.plan_calls += 1
            if self.plans:
                return self.plans.pop(0)
            return _PLAN_FINALIZE
        self.answer_calls += 1
        if self.answer is not None:
            return self.answer
        return _answer_for(user_payload, statement=self.answer_statement)


def _run(
    session: Session,
    settings: Settings,
    llm: FakeLLM | None,
    *,
    message: str,
    conditions: dict[str, Any] | None = None,
    state: str | None = None,
    mode: str = "single",
):
    payload = DecisionAgentRequest(
        message=message, state=state, mode=mode, conditions=conditions or {}
    )
    return run_decision_agent(
        session=session,
        clock=CLOCK,
        settings=settings,
        payload=payload,
        llm_client=llm,
        request_id="req-test",
    )


def _all_text(turn) -> str:
    return json.dumps(turn.data.model_dump(mode="json"), ensure_ascii=False)


def _seed_expired_entry(session: Session, *, slug: str, country: str) -> None:
    """One expired-only country, so the 'no current evidence' path is reachable."""
    if session.get(Country, country) is None:
        session.add(Country(code=country, name="测试国"))
    if session.get(Category, "product-certification") is None:
        session.add(
            Category(
                id="product-certification",
                slug="product-certification",
                name="产品认证",
                sort_order=1,
            )
        )
    body = "## 规则说明\n\n历史制度说明。"
    session.add(
        Entry(
            slug=slug,
            category_id="product-certification",
            title="已废止的建材准入制度",
            summary="历史条目，仅作背景参考。",
            body_md=body,
            scope="适用于历史期间进口的受管建材。",
            cost=None,
            cost_kind="unknown",
            duration=None,
            pitfalls=["已废止"],
            effective_from=date(2020, 1, 1),
            last_verified=date(2026, 1, 10),
            review_cycle_days=180,
            status="expired",
            search_text=build_search_text(["已废止的建材准入制度", "建材", body]),
        )
    )
    session.flush()
    session.add(EntryCountry(entry_slug=slug, country_code=country, position=0))
    session.add(EntryStep(entry_slug=slug, sort_order=1, title="核对", detail="核对最新公告"))
    session.add(
        Source(
            entry_slug=slug,
            position=0,
            publisher="Test Authority",
            title="Repealed Notice",
            url="https://example.org/repealed",
            published_at=None,
            quote="Repealed historical notice.",
        )
    )
    session.commit()


# --------------------------------------------------------------- ledger


def _ke_detail(session: Session):
    entry = repo.get_entry(session, KE_PVOC)
    assert entry is not None
    return content_service.entry_detail(session, entry, CLOCK.today())


def test_ledger_absorb_is_idempotent_and_projects_per_country(
    seeded: None, session: Session, db_url: str
) -> None:
    settings = _settings(db_url)
    extraction = extract_context(
        session, "肯尼亚建材 PVoC", DecisionConditionsInput(destination_country="KE")
    )
    cands = retrieve_for_country(session, CLOCK, "KE", extraction, settings.decision_max_candidates)
    assert cands

    ledger = Ledger()
    assert ledger.absorb(cands) == len(cands)
    assert ledger.absorb(cands) == 0  # same candidates never counted twice
    assert len(ledger.details) == len(cands)

    projected = ledger.project("KE")
    assert {c.detail.slug for c in projected} == {c.detail.slug for c in cands}
    assert all(c.country_code == "KE" for c in projected)
    assert ledger.project("NG") == []  # projection is strictly country-scoped


def test_ledger_hydrate_restores_current_source_ids(
    seeded: None, session: Session
) -> None:
    detail = _ke_detail(session)
    url = detail.sources[0].url
    expected_id = detail.sources[0].id

    ledger = Ledger()
    assert ledger.hydrate(session, CLOCK, [(KE_PVOC, url)]) == 1
    # Token carries URLs; the in-request citation key is resolved from the DB.
    assert ledger.urls[(KE_PVOC, url)] == expected_id


def test_ledger_hydrate_skips_unpublished_entry_and_unknown_url(
    seeded: None, session: Session
) -> None:
    detail = _ke_detail(session)
    url = detail.sources[0].url

    assert Ledger().hydrate(session, CLOCK, [(KE_PVOC, "https://example.org/not-a-source")]) == 0

    entry = repo.get_entry(session, KE_PVOC)
    assert entry is not None
    entry.status = "draft"
    session.commit()
    assert Ledger().hydrate(session, CLOCK, [(KE_PVOC, url)]) == 0


# --------------------------------------------------------------- signed state


def test_state_round_trip_and_tamper_and_expiry() -> None:
    secret = "unit-test-secret"
    original = state_mod.AgentState(
        conditions=DecisionConditionsInput(destination_country="KE"),
        asked=["hs_code"],
        evidence=[(KE_PVOC, "https://example.org/a")],
        turns=2,
    )
    token = state_mod.save(original, secret)
    assert len(token) < 2048

    restored = state_mod.load(token, secret)
    assert restored.conditions.destination_country == "KE"
    assert restored.asked == ["hs_code"]
    assert restored.evidence == [(KE_PVOC, "https://example.org/a")]
    assert restored.turns == 2

    # A tampered signature, a wrong secret or an aged token is a new session,
    # never an error the user has to recover from.
    assert state_mod.load(token[:-1] + ("x" if token[-1] != "x" else "y"), secret).turns == 0
    assert state_mod.load(token, "other-secret").turns == 0
    assert state_mod.load("garbage", secret).turns == 0
    assert state_mod.load(None, secret).turns == 0
    aged = state_mod.load(token, secret, now=2**31)
    assert aged.turns == 0


def test_state_token_stays_small_for_the_whole_seed_corpus(
    seeded: None, session: Session, db_url: str
) -> None:
    """Worst case: every seeded country searched, all evidence carried forward."""
    settings = _settings(db_url)
    ledger = Ledger()
    for code in ("AO", "CV", "GH", "GW", "KE", "MZ", "NG", "ST", "TZ", "UG", "ZA"):
        extraction = extract_context(
            session, "建材 合规", DecisionConditionsInput(destination_country=code)
        )
        ledger.absorb(
            retrieve_for_country(
                session, CLOCK, code, extraction, settings.decision_max_candidates
            )
        )
    refs = ledger.refs()
    assert len(refs) > 20
    token = state_mod.save(state_mod.AgentState(evidence=refs), "unit-test-secret")
    assert len(token) < 2048  # MAX_EVIDENCE keeps the token bounded


# --------------------------------------------------------------- tools


def test_search_entries_hits_expected_slug_and_validates_country(
    seeded: None, session: Session, db_url: str
) -> None:
    settings = _settings(db_url)
    extraction = extract_context(
        session, "肯尼亚建材 PVoC", DecisionConditionsInput(destination_country="KE")
    )
    ledger = Ledger()

    bad = search_entries(session, CLOCK, settings, ledger, extraction, {"country": "KEN"})
    assert "参数错误" in bad.content and bad.added == 0

    result = search_entries(
        session, CLOCK, settings, ledger, extraction, {"country": "KE", "probes": ["PVoC"]}
    )
    assert KE_PVOC in result.content
    assert result.added == result.total >= 1

    again = search_entries(
        session, CLOCK, settings, ledger, extraction, {"country": "KE", "probes": ["PVoC"]}
    )
    assert again.added == 0  # ledger size is monotonic, never duplicated
    assert again.total == result.total


def test_get_entry_returns_message_for_unknown_slug(
    seeded: None, session: Session, db_url: str
) -> None:
    settings = _settings(db_url)
    extraction = extract_context(
        session, "肯尼亚建材", DecisionConditionsInput(destination_country="KE")
    )
    ledger = Ledger()

    missing = get_entry(session, CLOCK, settings, ledger, extraction, {"slug": "no-such-entry"})
    assert "不存在或未公开" in missing.content
    assert (missing.added, missing.total) == (0, 0)

    found = get_entry(session, CLOCK, settings, ledger, extraction, {"slug": KE_PVOC})
    assert found.added == 1 and found.total == 1
    assert "适用范围" in found.content and "正文节选" in found.content


# --------------------------------------------------------------- loop


def test_missing_destination_country_asks_before_spending_a_model_call(
    seeded: None, session: Session, db_url: str
) -> None:
    llm = FakeLLM()
    turn = _run(session, _settings(db_url), llm, message="我要出口一批建材，需要核对合规要求")

    assert turn.status == "needs_input"
    assert turn.data.status == "needs_clarification"
    assert turn.steps == []
    assert (llm.plan_calls, llm.answer_calls) == (0, 0)
    assert turn.state


def test_search_then_finalize_resolves_every_citation(
    seeded: None, session: Session, db_url: str
) -> None:
    llm = FakeLLM([_plan_call_tool(), _PLAN_FINALIZE])
    turn = _run(
        session,
        _settings(db_url),
        llm,
        message="肯尼亚进口建材需要哪些装运前合规手续？",
        conditions={"destination_country": "KE"},
    )

    assert turn.status == "answered"
    assert turn.data.status == "answered"
    assert turn.data.meta.llm_used is True
    assert [s.tool for s in turn.steps] == ["search_entries"]
    assert turn.steps[0].added >= 1 and turn.steps[0].total >= 1
    assert llm.plan_calls == 2 and llm.answer_calls == 1

    # Every citation resolves back to a ledger entry of the target country.
    ledger = Ledger()
    ledger.hydrate(session, CLOCK, state_mod.load(turn.state, "unit-test-secret").evidence)
    allowed = {
        (cand.detail.slug, src.id)
        for cand in ledger.project("KE")
        for src in cand.detail.sources
    }
    assert turn.data.facts
    for fact in turn.data.facts:
        assert fact.citations
        for citation in fact.citations:
            assert (citation.entry_slug, citation.source_id) in allowed
            assert citation.country_code == "KE"


def test_planner_non_json_falls_back_without_raising(
    seeded: None, session: Session, db_url: str
) -> None:
    llm = FakeLLM(["这不是 JSON", "这也不是", '{"action": "unknown"}'])
    turn = _run(
        session,
        _settings(db_url),
        llm,
        message="肯尼亚建材 PVoC 要求",
        conditions={"destination_country": "KE"},
    )

    assert turn.status in ("answered", "insufficient_evidence")
    assert llm.plan_calls == 1  # a broken plan stops planning instead of retrying
    assert turn.steps and turn.steps[0].note == "规划失败，改用现有台账作答"


def test_failing_tool_is_recorded_and_the_loop_continues(
    seeded: None, session: Session, db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.agent import loop as loop_mod

    def boom(*args: Any, **kwargs: Any):
        raise RuntimeError("tool exploded")

    monkeypatch.setitem(loop_mod.TOOLS, "search_entries", boom)
    llm = FakeLLM([_plan_call_tool(), _PLAN_FINALIZE])
    turn = _run(
        session,
        _settings(db_url),
        llm,
        message="肯尼亚建材 PVoC 要求",
        conditions={"destination_country": "KE"},
    )

    assert [s.note for s in turn.steps] == ["执行失败"]
    assert llm.plan_calls == 2  # the loop kept planning after the failure
    assert turn.status in ("answered", "insufficient_evidence")


def test_unknown_tool_is_skipped_without_ending_the_turn(
    seeded: None, session: Session, db_url: str
) -> None:
    llm = FakeLLM(
        [json.dumps({"action": "call_tool", "tool": "drop_table", "args": {}}), _plan_call_tool()]
    )
    turn = _run(
        session,
        _settings(db_url, agent_max_steps=3, agent_max_llm_calls=3),
        llm,
        message="肯尼亚建材 PVoC 要求",
        conditions={"destination_country": "KE"},
    )

    assert [s.tool for s in turn.steps] == ["drop_table", "search_entries"]
    assert turn.steps[0].note == "未知工具"
    assert turn.status == "answered"


def test_step_budget_of_one_plans_exactly_once(
    seeded: None, session: Session, db_url: str
) -> None:
    llm = FakeLLM([_plan_call_tool(), _plan_call_tool(), _plan_call_tool()])
    turn = _run(
        session,
        _settings(db_url, agent_max_steps=1),
        llm,
        message="肯尼亚建材 PVoC 要求",
        conditions={"destination_country": "KE"},
    )

    assert llm.plan_calls == 1
    assert len(turn.steps) == 1
    assert turn.status == "answered"


def test_llm_call_budget_caps_planning(seeded: None, session: Session, db_url: str) -> None:
    llm = FakeLLM([_plan_call_tool() for _ in range(6)])
    turn = _run(
        session,
        _settings(db_url, agent_max_steps=8, agent_max_llm_calls=2),
        llm,
        message="肯尼亚建材 PVoC 要求",
        conditions={"destination_country": "KE"},
    )

    assert llm.plan_calls == 2
    assert turn.status == "answered"


def test_ask_user_returns_sanitized_questions_once(
    seeded: None, session: Session, db_url: str
) -> None:
    plan = json.dumps(
        {
            "action": "ask_user",
            "questions": [
                {"key": "hs_code", "question": "请提供 HS 编码", "why_it_matters": "决定是否受管"},
                {"key": "hs_code", "question": "重复的 key", "why_it_matters": "应被丢弃"},
                {"key": "incomplete", "question": "缺少字段"},
                {
                    "key": "cert",
                    "question": "<script>alert(1)</script>是否已出证？",
                    "why_it_matters": "影响装运前安排",
                },
                {"key": "extra", "question": "第三个问题", "why_it_matters": "超出上限"},
            ],
        }
    )
    llm = FakeLLM([plan])
    settings = _settings(db_url)
    turn = _run(
        session,
        settings,
        llm,
        message="肯尼亚建材 PVoC 要求",
        conditions={"destination_country": "KE"},
    )

    assert turn.status == "needs_input"
    keys = [q.key for q in turn.data.open_questions]
    assert keys == ["hs_code", "cert"]  # deduped, completed-only, capped at 2
    assert "<" not in _all_text(turn) and ">" not in _all_text(turn)
    assert llm.answer_calls == 0

    # The same question is not asked again on the next turn.
    restored = state_mod.load(turn.state, settings.agent_state_secret or "")
    assert restored.asked == ["hs_code", "cert"]
    assert turn.data.headline_recommendation.startswith("需要先补充下方条件")


def test_premature_shipment_phrasing_is_rejected_on_every_turn(
    seeded: None, session: Session, db_url: str
) -> None:
    """Stage 5 keeps guarding the answer: the agent cannot talk its way past it."""
    settings = _settings(db_url)
    state: str | None = None
    for _ in range(2):
        llm = FakeLLM(
            [_plan_call_tool(), _PLAN_FINALIZE],
            answer_statement="可直接装船，到港再补证即可。",
        )
        turn = _run(
            session,
            settings,
            llm,
            message="能不能先装船，到港再补证？货发肯尼亚。",
            conditions={"destination_country": "KE"},
            state=state,
        )
        text = _all_text(turn)
        assert turn.data.degraded_reason == "citation_validation_failed"
        for phrase in _SHIPMENT_CLEARANCE_PHRASES:
            assert phrase not in text
        state = turn.state


def test_ungrounded_amount_is_rejected_and_unknown_cost_stays_explicit(
    seeded: None, session: Session, db_url: str
) -> None:
    llm = FakeLLM(
        [_plan_call_tool(), _PLAN_FINALIZE],
        answer_statement="办理 PVoC 的官方费用为 USD 999999，三天出证。",
    )
    turn = _run(
        session,
        _settings(db_url),
        llm,
        message="肯尼亚建材 PVoC 的官方费用是多少？",
        conditions={"destination_country": "KE"},
    )

    text = _all_text(turn)
    assert turn.data.degraded_reason == "citation_validation_failed"
    assert "999999" not in text
    assert "官方来源未说明" in text


def test_ranking_phrases_never_appear_for_a_two_country_question(
    seeded: None, session: Session, db_url: str
) -> None:
    """v1 has no compare mode: a ranking question is answered for one country only."""
    with pytest.raises(ValueError):
        DecisionAgentRequest(message="KE 和 NG 哪个更容易进？", mode="compare")

    llm = FakeLLM([_plan_call_tool(), _PLAN_FINALIZE])
    turn = _run(
        session,
        _settings(db_url),
        llm,
        message="KE 和 NG 哪个更容易进？先说肯尼亚。",
        conditions={"destination_country": "KE"},
    )

    text = _all_text(turn)
    for phrase in _RANKING_FORBIDDEN_PHRASES:
        assert phrase not in text
    assert [c.code for c in turn.data.applicability_scope.countries] == ["KE"]


def test_country_without_public_entries_is_insufficient_evidence(
    seeded: None, session: Session, db_url: str
) -> None:
    llm = FakeLLM([_plan_call_tool(country="RW"), _PLAN_FINALIZE])
    turn = _run(
        session,
        _settings(db_url),
        llm,
        message="卢旺达进口建材需要什么手续？",
        conditions={"destination_country": "RW"},
    )

    assert turn.status == "insufficient_evidence"
    assert turn.data.status == "insufficient_evidence"
    assert turn.data.facts == []
    assert llm.answer_calls == 0  # nothing to ground an answer in


def test_expired_only_country_is_insufficient_evidence(
    seeded: None, session: Session, db_url: str
) -> None:
    _seed_expired_entry(session, slug="testland-legacy-rules", country="RW")

    llm = FakeLLM([_plan_call_tool(country="RW"), _PLAN_FINALIZE])
    turn = _run(
        session,
        _settings(db_url),
        llm,
        message="卢旺达进口建材需要什么手续？",
        conditions={"destination_country": "RW"},
    )

    assert turn.status == "insufficient_evidence"
    assert llm.answer_calls == 0
    assert "失效" in _all_text(turn)


def test_three_turns_share_state_without_duplicating_evidence(
    seeded: None, session: Session, db_url: str
) -> None:
    settings = _settings(db_url)
    state: str | None = None
    totals: list[int] = []
    for turn_index in range(3):
        llm = FakeLLM([_plan_call_tool(), _PLAN_FINALIZE])
        turn = _run(
            session,
            settings,
            llm,
            message="肯尼亚建材 PVoC 要求",
            conditions={"destination_country": "KE"},
            state=state,
        )
        assert turn.status == "answered"
        totals.append(turn.steps[0].total)
        decoded = state_mod.load(turn.state, settings.agent_state_secret or "")
        assert decoded.turns == turn_index + 1
        assert decoded.evidence
        assert len(decoded.evidence) == len(set(decoded.evidence))
        state = turn.state

    # Re-absorbing hydrated evidence must not inflate the ledger.
    assert totals[0] == totals[1] == totals[2]


def test_conditions_from_an_earlier_turn_are_remembered(
    seeded: None, session: Session, db_url: str
) -> None:
    settings = _settings(db_url)
    first = _run(
        session,
        settings,
        FakeLLM([_plan_call_tool(), _PLAN_FINALIZE]),
        message="肯尼亚建材 PVoC 要求",
        conditions={"destination_country": "KE"},
    )
    # Second turn carries no explicit country: it must come from the token.
    second = _run(
        session,
        settings,
        FakeLLM([_PLAN_FINALIZE]),
        message="那费用和周期呢？",
        state=first.state,
    )

    assert second.status == "answered"
    assert [c.code for c in second.data.applicability_scope.countries] == ["KE"]


def test_country_mentioned_only_in_prose_survives_the_next_turn(
    seeded: None, session: Session, db_url: str
) -> None:
    """Turn 1 names 肯尼亚 only in free text; turn 2 must not ask for it again.

    Regression: conditions were merged from the request payload only, so a
    country resolved by ``extract_context`` was dropped from the signed token
    and the user was re-asked on the next turn.
    """
    settings = _settings(db_url)
    first = _run(
        session,
        settings,
        FakeLLM([_plan_call_tool(), _PLAN_FINALIZE]),
        message="我要往肯尼亚出口建材，需要什么认证？",
    )
    assert first.status == "answered"

    second = _run(
        session,
        settings,
        FakeLLM([_PLAN_FINALIZE]),
        message="那费用和周期呢？",
        state=first.state,
    )

    assert second.status == "answered"
    assert [c.code for c in second.data.applicability_scope.countries] == ["KE"]
    assert "destination_country" in {item.key for item in second.data.known_conditions}


def test_missing_llm_client_degrades_to_retrieval_only(
    seeded: None, session: Session, db_url: str
) -> None:
    turn = _run(
        session,
        _settings(db_url),
        None,
        message="肯尼亚建材 PVoC 要求",
        conditions={"destination_country": "KE"},
    )

    assert turn.status == "answered"
    assert turn.steps == []
    assert turn.data.status == "insufficient_evidence" or turn.data.degraded_reason is not None


def test_realtime_question_is_refused_without_any_model_call(
    seeded: None, session: Session, db_url: str
) -> None:
    llm = FakeLLM()
    turn = _run(
        session,
        _settings(db_url),
        llm,
        message="蒙巴萨现在堵港吗？实时等泊时间多久？",
        conditions={"destination_country": "KE"},
    )

    assert turn.status == "refused"
    assert (llm.plan_calls, llm.answer_calls) == (0, 0)


# --------------------------------------------------------------- route


@pytest.fixture()
def agent_app(engine, db_url: str):
    application = create_app()
    application.dependency_overrides[deps.get_clock] = lambda: CLOCK
    return application


def test_route_requires_feature_flag_and_secret(agent_app, db_url: str) -> None:
    with TestClient(agent_app) as client:
        agent_app.dependency_overrides[deps.get_settings_dep] = lambda: Settings(
            database_url=db_url
        )
        res = client.post("/api/v1/decision-agent", json={"message": "你好"})
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "SERVICE_UNAVAILABLE"

        agent_app.dependency_overrides[deps.get_settings_dep] = lambda: Settings(
            database_url=db_url, decision_agent_enabled=True
        )
        res = client.post("/api/v1/decision-agent", json={"message": "你好"})
        assert res.status_code == 503

        agent_app.dependency_overrides[deps.get_settings_dep] = lambda: Settings(
            database_url=db_url, decision_agent_enabled=True, agent_state_secret="s"
        )
        agent_app.dependency_overrides[deps.get_agent_llm_client] = lambda: None
        res = client.post("/api/v1/decision-agent", json={"message": "你好"})
        assert res.status_code == 503  # no model configured


def test_route_validates_payload_and_rate_limits(
    seeded: None, agent_app, db_url: str
) -> None:
    settings = _settings(db_url)
    agent_app.dependency_overrides[deps.get_settings_dep] = lambda: settings
    agent_app.dependency_overrides[deps.get_agent_llm_client] = lambda: FakeLLM(
        [_plan_call_tool(), _PLAN_FINALIZE]
    )

    with TestClient(agent_app) as client:
        empty = client.post("/api/v1/decision-agent", json={"message": "   "})
        assert empty.status_code == 422

        too_long = client.post(
            "/api/v1/decision-agent",
            json={"message": "建" * (settings.decision_question_max_chars + 1)},
        )
        assert too_long.status_code == 422
        assert too_long.json()["error"]["code"] == "VALIDATION_ERROR"

        compare = client.post(
            "/api/v1/decision-agent", json={"message": "对比 KE 和 NG", "mode": "compare"}
        )
        assert compare.status_code == 422

        body = {"message": "肯尼亚建材 PVoC 要求", "conditions": {"destination_country": "KE"}}
        statuses = [
            client.post("/api/v1/decision-agent", json=body).status_code for _ in range(7)
        ]
        assert statuses[:5].count(200) == 5
        assert statuses[-1] == 429  # own bucket: 6 requests per window


def test_route_returns_turn_envelope(seeded: None, agent_app, db_url: str) -> None:
    agent_app.dependency_overrides[deps.get_settings_dep] = lambda: _settings(db_url)
    agent_app.dependency_overrides[deps.get_agent_llm_client] = lambda: FakeLLM(
        [_plan_call_tool(), _PLAN_FINALIZE]
    )

    with TestClient(agent_app) as client:
        res = client.post(
            "/api/v1/decision-agent",
            json={
                "message": "肯尼亚建材 PVoC 要求",
                "conditions": {"destination_country": "KE"},
            },
        )
        assert res.status_code == 200, res.text
        data = res.json()["data"]
        assert set(data) == {"status", "state", "steps", "data"}
        assert data["status"] == "answered"
        assert data["state"]
        assert data["steps"][0]["tool"] == "search_entries"
        assert data["data"]["meta"]["llm_used"] is True

        health = client.get("/api/v1/health").json()["data"]
        assert health["agent"] == {
            "enabled": True,
            "llm_configured": True,
            "state_secret_configured": True,
        }
