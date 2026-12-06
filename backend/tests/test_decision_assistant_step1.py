"""Step 1 tests for POST /api/v1/decision-assistant (deterministic pipeline & API foundation)."""

# 线上仓库已收录南非（ZA）条目，“库中无资料”场景改用尚未收录的摩洛哥（MA）。

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api import deps
from app.core.clock import FixedClock
from app.core.config import Settings, get_settings
from app.db import session as db_session
from app.main import create_app
from app.models import Category, Country, Entry, EntryCountry, EntryIndustry, EntryStep, Source
from app.services.normalize import build_search_text


def _seed_custom_entry(
    session: Session,
    *,
    slug: str,
    country_code: str,
    country_name: str,
    title: str,
    summary: str,
    status: str = "published",
    last_verified: date = date(2026, 11, 20),
    review_cycle_days: int = 30,
    body_md: str = "## 规则说明\n\n测试正文。",
    source_title: str = "Official Notice",
    source_publisher: str = "Test Authority",
    source_quote: str = "Official test quote.",
    published_at: date | None = None,
    effective_from: date | None = None,
) -> None:
    if session.get(Country, country_code) is None:
        session.add(Country(code=country_code, name=country_name))
    if session.get(Category, "product-certification") is None:
        session.add(
            Category(
                id="product-certification",
                slug="product-certification",
                name="产品认证",
                sort_order=1,
            )
        )
    search_text = build_search_text([title, summary, body_md, source_quote, "建材"])
    entry = Entry(
        slug=slug,
        category_id="product-certification",
        title=title,
        summary=summary,
        body_md=body_md,
        scope=f"适用于进口 {country_name} 的受管建材。",
        cost=None,
        cost_kind="unknown",
        duration=None,
        pitfalls=["测试风险提示"],
        effective_from=effective_from,
        last_verified=last_verified,
        review_cycle_days=review_cycle_days,
        status=status,
        search_text=search_text,
    )
    session.add(entry)
    session.flush()
    session.add(EntryCountry(entry_slug=slug, country_code=country_code, position=0))
    session.add(EntryIndustry(entry_slug=slug, industry="建材", position=0))
    session.add(
        EntryStep(entry_slug=slug, sort_order=1, title="核对清单", detail="核对官方受管产品清单")
    )
    session.add(
        Source(
            entry_slug=slug,
            position=0,
            publisher=source_publisher,
            title=source_title,
            url="https://example.org/official-notice",
            published_at=published_at,
            quote=source_quote,
        )
    )
    session.commit()


def test_decision_settings_defaults_and_clamping(monkeypatch) -> None:
    defaults = Settings()
    assert defaults.decision_llm_base_url is None
    assert defaults.decision_llm_api_key is None
    assert defaults.decision_llm_model == "deepseek-chat"
    assert defaults.decision_llm_timeout_seconds == 15.0
    assert defaults.decision_rate_limit == 20
    assert defaults.decision_rate_window_seconds == 60
    assert defaults.decision_question_max_chars == 2000
    assert defaults.decision_max_candidates == 8

    # Direct instantiation clamping
    clamped = Settings(
        decision_llm_timeout_seconds=-5.0,
        decision_rate_limit=0,
        decision_rate_window_seconds=-10,
        decision_question_max_chars=0,
        decision_max_candidates=0,
        decision_llm_model="   ",
    )
    assert clamped.decision_llm_timeout_seconds > 0
    assert clamped.decision_rate_limit >= 1
    assert clamped.decision_rate_window_seconds >= 1
    assert clamped.decision_question_max_chars >= 1
    assert clamped.decision_max_candidates >= 1
    assert clamped.decision_llm_model == "deepseek-chat"

    nan_clamped = Settings(decision_llm_timeout_seconds=float("nan"))
    assert nan_clamped.decision_llm_timeout_seconds == 15.0

    inf_clamped = Settings(decision_llm_timeout_seconds=float("inf"))
    assert inf_clamped.decision_llm_timeout_seconds == 15.0

    # Env var loading & clamping
    monkeypatch.setenv("DECISION_LLM_BASE_URL", " https://api.example.com/v1 ")
    monkeypatch.setenv("DECISION_LLM_API_KEY", "  ")
    monkeypatch.setenv("DECISION_LLM_MODEL", "qwen-plus")
    monkeypatch.setenv("DECISION_LLM_TIMEOUT_SECONDS", "0")
    monkeypatch.setenv("DECISION_RATE_LIMIT", "0")
    monkeypatch.setenv("DECISION_RATE_WINDOW_SECONDS", "30")
    monkeypatch.setenv("DECISION_QUESTION_MAX_CHARS", "1500")
    monkeypatch.setenv("DECISION_MAX_CANDIDATES", "5")

    loaded = get_settings()
    assert loaded.decision_llm_base_url == "https://api.example.com/v1"
    assert loaded.decision_llm_api_key is None
    assert loaded.decision_llm_model == "qwen-plus"
    assert loaded.decision_llm_timeout_seconds > 0
    assert loaded.decision_rate_limit == 1
    assert loaded.decision_rate_window_seconds == 30
    assert loaded.decision_question_max_chars == 1500
    assert loaded.decision_max_candidates == 5


def test_mombasa_without_destination_needs_clarification(seeded_client: TestClient) -> None:
    response = seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "single",
            "question": "我们准备从中国出口一批瓷砖，经蒙巴萨港交货。客户说可以先装船、到港再补证。现在该不该让货代安排装船？",
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]

    assert data["mode"] == "single"
    assert data["status"] == "needs_clarification"
    assert data["degraded_reason"] is None
    assert data["meta"]["llm_used"] is False
    assert data["meta"]["candidate_count"] == 0
    assert data["applicability_scope"]["countries"] == []
    assert data["facts"] == []
    assert data["comparison_rows"] == []

    conds = {item["key"]: item for item in data["known_conditions"]}
    assert "destination_country" not in conds
    assert conds["origin_country"]["source"] == "rule"
    assert "CN" in conds["origin_country"]["value"]
    assert conds["transit_port"]["source"] == "rule"
    assert "Mombasa" in conds["transit_port"]["value"]
    assert conds["product"]["source"] == "rule"
    assert "瓷砖" in conds["product"]["value"]
    assert conds["shipment_stage"]["source"] == "rule"
    assert "before_shipment" in conds["shipment_stage"]["value"]

    assert 1 <= len(data["open_questions"]) <= 2
    assert any("肯尼亚" in q["question"] or "过境" in q["question"] for q in data["open_questions"])
    assert any("Mombasa" in note or "蒙巴萨" in note for note in data["applicability_scope"]["transit_notes"])


def test_mombasa_to_kampala_scopes_strictly_to_uganda(seeded_client: TestClient) -> None:
    response = seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "single",
            "question": "瓷砖经蒙巴萨到坎帕拉，按哪个国家办？",
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]

    assert data["status"] == "retrieval_only"
    assert data["degraded_reason"] == "missing_api_key"
    assert data["meta"]["llm_used"] is False
    assert data["meta"]["candidate_count"] >= 1

    conds = {item["key"]: item for item in data["known_conditions"]}
    assert conds["destination_country"]["source"] == "rule"
    assert "UG" in conds["destination_country"]["value"]
    assert "Mombasa" in conds["transit_port"]["value"]
    assert "KE" in conds["transit_country"]["value"]

    assert [c["code"] for c in data["applicability_scope"]["countries"]] == ["UG"]
    assert len(data["facts"]) >= 1
    for fact in data["facts"]:
        assert fact["country_code"] == "UG"
        for cit in fact["citations"]:
            assert cit["country_code"] == "UG"
            assert cit["entry_slug"] == "uganda-pvoc-building-materials"
            assert not cit["entry_slug"].startswith("kenya-")

    transit_text = " ".join(data["applicability_scope"]["transit_notes"])
    assert "Mombasa" in transit_text
    assert "过境" in transit_text


def test_conditions_override_and_reretrieval(seeded_client: TestClient) -> None:
    question = "我们准备从中国出口一批瓷砖，经蒙巴萨港交货。客户说可以先装船、到港再补证。"

    res_ke = seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "single",
            "question": question,
            "conditions": {"destination_country": "ke"},
        },
    )
    assert res_ke.status_code == 200
    ke_data = res_ke.json()["data"]
    assert ke_data["status"] == "retrieval_only"
    ke_conds = {item["key"]: item for item in ke_data["known_conditions"]}
    assert ke_conds["destination_country"]["source"] == "user"
    assert "KE" in ke_conds["destination_country"]["value"]
    ke_slugs = {c["entry_slug"] for f in ke_data["facts"] for c in f["citations"]}
    assert "kenya-pvoc-building-materials" in ke_slugs
    assert all(slug.startswith("kenya-") for slug in ke_slugs)

    # Re-run with UG condition: must re-retrieve UG only and drop all KE citations.
    res_ug = seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "single",
            "question": question,
            "conditions": {"destination_country": "UG"},
        },
    )
    assert res_ug.status_code == 200
    ug_data = res_ug.json()["data"]
    assert ug_data["status"] == "retrieval_only"
    ug_conds = {item["key"]: item for item in ug_data["known_conditions"]}
    assert ug_conds["destination_country"]["source"] == "user"
    assert "UG" in ug_conds["destination_country"]["value"]
    ug_slugs = {c["entry_slug"] for f in ug_data["facts"] for c in f["citations"]}
    assert ug_slugs == {"uganda-pvoc-building-materials"}


def test_per_source_unverified_isolation_three_dates_and_nulls(seeded_client: TestClient) -> None:
    # 1. Uganda: only UNBS Public Notice is flagged; UNBS Fees & SGS remain unflagged.
    ug_data = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "出口建材到乌干达的 PVoC 与费用要求"},
    ).json()["data"]
    ug_cits = [c for f in ug_data["facts"] for c in f["citations"]]
    assert ug_cits
    notice_cits = [c for c in ug_cits if "Public Notice" in c["title"]]
    fee_cits = [c for c in ug_cits if "Applicable PVoC inspection fees" in c["title"]]
    sgs_cits = [c for c in ug_cits if c["publisher"] == "SGS"]
    assert notice_cits and all(c["unverified_source_note"] for c in notice_cits)
    assert fee_cits and all(c["unverified_source_note"] is None for c in fee_cits)
    assert sgs_cits and all(c["unverified_source_note"] is None for c in sgs_cits)

    # Verify 3 separated dates + null preservation
    assert notice_cits[0]["published_at"] == "2025-08-01"
    assert notice_cits[0]["last_verified"] == "2026-11-28"
    assert notice_cits[0]["effective_from"] is None
    assert fee_cits[0]["published_at"] is None
    assert "官方来源未说明" in ug_data["facts"][0]["statement"]  # duration is null

    # 2. Kenya: only KEBS is flagged; KRA & Intertek remain unflagged.
    ke_data = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "出口瓷砖到肯尼亚 PVoC 怎么办理"},
    ).json()["data"]
    ke_cits = [c for f in ke_data["facts"] for c in f["citations"]]
    kebs_cits = [c for c in ke_cits if "Kenya Bureau of Standards" in c["publisher"]]
    kra_cits = [c for c in ke_cits if "Kenya Revenue Authority" in c["publisher"]]
    intertek_cits = [c for c in ke_cits if "Intertek" in c["publisher"]]
    assert kebs_cits and all(
        c["unverified_source_note"] and "未能直接复核" in c["unverified_source_note"]
        for c in kebs_cits
    )
    assert kra_cits and all(c["unverified_source_note"] is None for c in kra_cits)
    assert intertek_cits and all(c["unverified_source_note"] is None for c in intertek_cits)
    assert "官方来源未说明" in ke_data["facts"][0]["statement"]

    # 3. Tanzania: TBS Handbook 2026 & HS Codes PDF are flagged; SGS remains unflagged.
    tz_data = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "出口建材到坦桑尼亚 PVoC 清单要求"},
    ).json()["data"]
    tz_cits = [c for f in tz_data["facts"] for c in f["citations"]]
    tbs_handbook = [c for c in tz_cits if c["title"] == "TBS Handbook 2026"]
    tbs_hs = [c for c in tz_cits if "HS Codes" in c["title"]]
    tz_sgs = [c for c in tz_cits if c["publisher"] == "SGS"]
    assert tbs_handbook and all(c["unverified_source_note"] for c in tbs_handbook)
    assert tbs_hs and all(c["unverified_source_note"] for c in tbs_hs)
    assert tz_sgs and all(c["unverified_source_note"] is None for c in tz_sgs)


def test_draft_isolation_due_expired_and_unrecorded_country(
    seeded_client: TestClient, session: Session
) -> None:
    # Seed draft-only country ET, due-only country RW, expired-only country ZM
    _seed_custom_entry(
        session,
        slug="et-draft-secret",
        country_code="ET",
        country_name="埃塞俄比亚",
        title="INTERNAL DRAFT SECRET TITLE",
        summary="Draft summary must never leak",
        status="draft",
        source_quote="SECRET DRAFT QUOTE",
    )
    _seed_custom_entry(
        session,
        slug="rw-due-entry",
        country_code="RW",
        country_name="卢旺达",
        title="卢旺达待复核测试条目",
        summary="卢旺达测试合规要求",
        status="published",
        last_verified=date(2026, 10, 31),
        review_cycle_days=30,  # FixedClock is 2026-11-30 => due!
    )
    _seed_custom_entry(
        session,
        slug="zm-expired-entry",
        country_code="ZM",
        country_name="赞比亚",
        title="赞比亚已失效历史条目",
        summary="赞比亚历史规则",
        status="expired",
        last_verified=date(2025, 1, 1),
        review_cycle_days=90,
    )

    # 1. Draft-only country ET -> zero visibility
    et_res = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "出口瓷砖到埃塞俄比亚怎么办理"},
    )
    assert et_res.status_code == 200
    et_body = et_res.text
    et_data = et_res.json()["data"]
    assert et_data["status"] == "insufficient_evidence"
    assert et_data["meta"]["candidate_count"] == 0
    assert et_data["facts"] == []
    assert "INTERNAL DRAFT SECRET TITLE" not in et_body
    assert "SECRET DRAFT QUOTE" not in et_body
    assert "et-draft-secret" not in et_body

    # 2. Due-only country RW -> retrieval_only with due warning
    rw_data = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "出口瓷砖到卢旺达怎么办理"},
    ).json()["data"]
    assert rw_data["status"] == "retrieval_only"
    assert rw_data["facts"][0]["review_warning"] is not None
    assert "待复核" in rw_data["facts"][0]["review_warning"]
    assert rw_data["facts"][0]["citations"][0]["review_state"] == "due"
    assert rw_data["applicability_scope"]["review_warnings"]

    # 3. Expired-only country ZM -> insufficient_evidence with historical citations
    zm_data = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "出口瓷砖到赞比亚怎么办理"},
    ).json()["data"]
    assert zm_data["status"] == "insufficient_evidence"
    assert zm_data["facts"][0]["citations"][0]["review_state"] == "expired"
    assert "失效" in (zm_data["facts"][0]["review_warning"] or "")

    # 4. Unrecorded country MA -> insufficient_evidence & zero neighbor borrowing
    za_data = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "出口瓷砖到摩洛哥需要什么认证"},
    ).json()["data"]
    assert za_data["status"] == "insufficient_evidence"
    assert za_data["meta"]["candidate_count"] == 0
    assert za_data["facts"] == []
    assert [c["code"] for c in za_data["applicability_scope"]["countries"]] == ["MA"]


def test_realtime_port_congestion_out_of_scope(seeded_client: TestClient) -> None:
    response = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "今天拉各斯堵不堵，要不要改港？"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "insufficient_evidence"
    assert data["facts"] == []
    assert data["meta"]["candidate_count"] == 0
    boundaries = " ".join(data["applicability_scope"]["boundaries"])
    assert "实时" in boundaries
    assert "拥堵" in boundaries or "港况" in boundaries


def test_validation_body_limit_rate_limit_logging_and_modes(
    seeded_client: TestClient, app, caplog
) -> None:
    # 1. 422 validations
    assert seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "invalid", "question": "hello"},
    ).status_code == 422

    assert seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "   "},
    ).status_code == 422

    assert seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "single",
            "question": "出口瓷砖到肯尼亚",
            "conditions": {"destination_country": "KEN"},
        },
    ).status_code == 422

    assert seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "compare",
            "question": "对比一下",
            "conditions": {"compare_countries": ["KE", "KE"]},
        },
    ).status_code == 422

    assert seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "compare",
            "question": "对比一下",
            "conditions": {"compare_countries": ["KE"]},
        },
    ).status_code == 422

    # Question exceeding dynamic settings.decision_question_max_chars
    app.dependency_overrides[deps.get_settings_dep] = lambda: Settings(
        database_url="sqlite:///:memory:", decision_question_max_chars=10
    )
    over_len = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "这个问题的长度超过了十个字"},
    )
    assert over_len.status_code == 422
    assert over_len.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "question" in over_len.json()["error"]["fields"]
    app.dependency_overrides[deps.get_settings_dep] = lambda: Settings(
        database_url="sqlite:///:memory:", decision_question_max_chars=2000
    )

    # 2. 413 body size limit (> 32 KiB)
    huge_payload = json.dumps({"mode": "single", "question": "瓷砖" * 12000})
    too_large = seeded_client.post(
        "/api/v1/decision-assistant",
        content=huge_payload,
        headers={"content-type": "application/json"},
    )
    assert too_large.status_code == 413
    assert too_large.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"

    # 3. Sanitized logging check
    secret_question = "王总 13800138000 合同HT-9988 出口瓷砖到肯尼亚"
    with caplog.at_level(logging.INFO, logger="app.decision_assistant"):
        caplog.clear()
        ok = seeded_client.post(
            "/api/v1/decision-assistant",
            json={"mode": "single", "question": secret_question},
        )
        assert ok.status_code == 200
    log_text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "request_id=" in log_text
    assert "mode=single" in log_text
    assert "duration_ms=" in log_text
    assert "candidate_count=" in log_text
    assert "status=retrieval_only" in log_text
    assert "degraded_reason=missing_api_key" in log_text
    assert "王总" not in log_text
    assert "13800138000" not in log_text
    assert "HT-9988" not in log_text
    assert secret_question not in log_text

    # 4. Compare & Checklist baseline sanity
    cmp_res = seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "compare",
            "question": "瓷砖对比肯尼亚和尼日利亚",
            "conditions": {"compare_countries": ["KE", "NG"], "product": "瓷砖"},
        },
    )
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()["data"]
    assert [r["dimension"] for r in cmp_data["comparison_rows"]] == [
        "适用范围",
        "装运前事项",
        "单证",
        "费用/周期",
        "待核实项",
    ]

    chk_res = seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "checklist",
            "question": "导出乌干达建材装运前清单",
            "conditions": {"destination_country": "UG"},
        },
    )
    assert chk_res.status_code == 200
    chk_data = chk_res.json()["data"]
    assert len(chk_data["checklist"]) >= 1
    assert chk_data["comparison_rows"] == []

    # 5. Independent RateLimiter: reset limiter then exhaust exact 20/min budget
    app.state.decision_rate_limiter.reset()
    for _ in range(20):
        r = seeded_client.post(
            "/api/v1/decision-assistant",
            json={"mode": "single", "question": "肯尼亚 PVoC"},
        )
        assert r.status_code == 200
    limited = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "肯尼亚 PVoC"},
    )
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"

    # /submissions limiter remains unaffected!
    sub = seeded_client.post(
        "/api/v1/submissions",
        json={"type": "entry", "description": "独立限流测试投稿"},
    )
    assert sub.status_code == 201


def test_database_failure_returns_503(tmp_path: Path, monkeypatch) -> None:
    broken_db = f"sqlite:///{tmp_path / 'nonexistent_dir' / 'broken.sqlite3'}"
    monkeypatch.setenv("DATABASE_URL", broken_db)
    db_session.reset_engine()
    try:
        broken_app = create_app()
        broken_app.dependency_overrides[deps.get_clock] = lambda: FixedClock(date(2026, 11, 30))
        with TestClient(broken_app) as c:
            res = c.post(
                "/api/v1/decision-assistant",
                json={"mode": "single", "question": "出口瓷砖到肯尼亚"},
            )
            assert res.status_code == 503
            assert res.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    finally:
        db_session.reset_engine()


def test_edge_cases_non_ascii_iso_default_max_chars_and_compare_missing_country(
    seeded_client: TestClient, session: Session
) -> None:
    # Non-ASCII 2-char string must be rejected by ^[A-Z]{2}$ -> 422
    non_ascii = seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "single",
            "question": "出口瓷砖",
            "conditions": {"destination_country": "中文"},
        },
    )
    assert non_ascii.status_code == 422
    assert non_ascii.json()["error"]["code"] == "VALIDATION_ERROR"

    # Default 2000-char limit -> 2001 chars rejected with 422
    too_long = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "砖" * 2001},
    )
    assert too_long.status_code == 422
    assert "question" in too_long.json()["error"]["fields"]

    # Compare KE (has entries, cost=None) vs MA (unrecorded -> insufficient_data)
    cmp_res = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "compare", "question": "瓷砖对比肯尼亚和摩洛哥"},
    )
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()["data"]
    assert cmp_data["status"] == "retrieval_only"
    assert len(cmp_data["comparison_rows"]) == 5
    fee_row = next(r for r in cmp_data["comparison_rows"] if r["dimension"] == "费用/周期")
    ke_cell = next(c for c in fee_row["cells"] if c["country_code"] == "KE")
    za_cell = next(c for c in fee_row["cells"] if c["country_code"] == "MA")
    assert "官方来源未说明" in ke_cell["summary"]
    assert za_cell["status"] == "insufficient_data"
    assert "资料不足" in za_cell["summary"]
    assert za_cell["citations"] == []

    # Concise synthetic caveat without 《title》 flags matching publisher only
    _seed_custom_entry(
        session,
        slug="bj-concise-caveat",
        country_code="BJ",
        country_name="贝宁",
        title="贝宁测试条目",
        summary="贝宁准入",
        body_md="## 来源核验限制\n\n本条机构A来源未能直接复核。",
        source_publisher="机构A",
        source_title="Notice 1",
    )
    session.add(
        Source(
            entry_slug="bj-concise-caveat",
            position=1,
            publisher="机构B",
            title="Notice 2",
            url="https://example.org/b",
            published_at=None,
            quote="Verified B quote.",
        )
    )
    session.commit()
    bj_data = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "出口瓷砖到贝宁"},
    ).json()["data"]
    bj_cits = bj_data["facts"][0]["citations"]
    cit_a = next(c for c in bj_cits if c["publisher"] == "机构A")
    cit_b = next(c for c in bj_cits if c["publisher"] == "机构B")
    assert cit_a["unverified_source_note"] and "未能直接复核" in cit_a["unverified_source_note"]
    assert cit_b["unverified_source_note"] is None


def test_realtime_port_congestion_with_cargo_nouns_and_dugang_cue(
    seeded_client: TestClient,
) -> None:
    for question in (
        "今天拉各斯堵不堵，我这批瓷砖要不要改港？",
        "发往蒙巴萨的钢材今天堵港吗？",
    ):
        response = seeded_client.post(
            "/api/v1/decision-assistant",
            json={"mode": "single", "question": question},
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["status"] == "insufficient_evidence"
        assert data["facts"] == []
        assert data["meta"]["candidate_count"] == 0
        boundaries = " ".join(data["applicability_scope"]["boundaries"])
        assert "实时" in boundaries
        assert "港口拥堵" in boundaries or "港况" in boundaries


def test_transit_first_clause_and_port_shadowing_disambiguation(
    seeded_client: TestClient,
) -> None:
    # 1. Transit-first clause: KE transit, UG final destination
    res_ug = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "从肯尼亚蒙巴萨港过境，货物最终去乌干达"},
    )
    assert res_ug.status_code == 200
    ug_data = res_ug.json()["data"]
    assert ug_data["status"] == "retrieval_only"
    ug_conds = {item["key"]: item for item in ug_data["known_conditions"]}
    assert "UG" in ug_conds["destination_country"]["value"]
    assert "KE" in ug_conds["transit_country"]["value"]
    assert "Mombasa" in ug_conds["transit_port"]["value"]
    assert [c["code"] for c in ug_data["applicability_scope"]["countries"]] == ["UG"]
    assert ug_data["applicability_scope"]["transit_notes"]
    ug_cits = [c for f in ug_data["facts"] for c in f["citations"]]
    assert ug_cits
    assert all(c["country_code"] == "UG" for c in ug_cits)
    assert all(c["entry_slug"] == "uganda-pvoc-building-materials" for c in ug_cits)

    # 2. Destination port mentioned before subsequent transit port
    res_za = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "从中国出口瓷砖去南非德班，走蒙巴萨中转吗？"},
    )
    assert res_za.status_code == 200
    za_data = res_za.json()["data"]
    za_conds = {item["key"]: item for item in za_data["known_conditions"]}
    assert "ZA" in za_conds["destination_country"]["value"]
    assert "Mombasa" in za_conds["transit_port"]["value"]
    assert "KE" in za_conds["transit_port"]["value"]
    assert "KE" in za_conds["transit_country"]["value"]
    assert [c["code"] for c in za_data["applicability_scope"]["countries"]] == ["ZA"]
    transit_text = " ".join(za_data["applicability_scope"]["transit_notes"])
    assert "Mombasa" in transit_text
    assert "KE" in transit_text

    # 3. Transit country without transit port still emits transit_notes
    res_no_port = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "瓷砖经肯尼亚到乌干达按哪个国家办？"},
    )
    assert res_no_port.status_code == 200
    np_data = res_no_port.json()["data"]
    np_conds = {item["key"]: item for item in np_data["known_conditions"]}
    assert "UG" in np_conds["destination_country"]["value"]
    assert "KE" in np_conds["transit_country"]["value"]
    assert "transit_port" not in np_conds
    assert np_data["applicability_scope"]["transit_notes"]
    assert "KE" in " ".join(np_data["applicability_scope"]["transit_notes"])


def test_unverified_sources_short_title_and_contrast_clause_isolation(
    seeded_client: TestClient, session: Session
) -> None:
    # 1. Short titles ('CoC', 'Notice') must NOT be tainted by longer quoted titles
    _seed_custom_entry(
        session,
        slug="tg-short-title-isolation",
        country_code="TG",
        country_name="多哥",
        title="多哥短标题隔离测试",
        summary="多哥建材合规",
        body_md="## 来源核验限制\n\n《Kenya CoC Guide》未能直接复核；《Official Notice 2026》未能直接复核。",
        source_publisher="机构X",
        source_title="CoC",
    )
    for pos, title in enumerate(["Notice", "Kenya CoC Guide", "Official Notice 2026"], start=1):
        session.add(
            Source(
                entry_slug="tg-short-title-isolation",
                position=pos,
                publisher="机构X",
                title=title,
                url=f"https://example.org/tg/{pos}",
                published_at=None,
                quote=f"Quote for {title}",
            )
        )
    session.commit()

    tg_data = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "出口瓷砖到多哥需要什么认证"},
    ).json()["data"]
    tg_by_title = {c["title"]: c["unverified_source_note"] for c in tg_data["facts"][0]["citations"]}
    assert tg_by_title["CoC"] is None
    assert tg_by_title["Notice"] is None
    assert tg_by_title["Kenya CoC Guide"] is not None
    assert tg_by_title["Official Notice 2026"] is not None

    # 2. Comma-joined contrast sentence must NOT taint explicitly corroborated Doc Two
    _seed_custom_entry(
        session,
        slug="ci-contrast-clause-isolation",
        country_code="CI",
        country_name="科特迪瓦",
        title="科特迪瓦转折分句隔离测试",
        summary="科特迪瓦建材合规",
        body_md="## 流程\n\n注意：机构A 发布的《Doc One》未能直接复核，但机构A 的《Doc Two》不因此视为未核验。",
        source_publisher="机构A",
        source_title="Doc One",
    )
    session.add(
        Source(
            entry_slug="ci-contrast-clause-isolation",
            position=1,
            publisher="机构A",
            title="Doc Two",
            url="https://example.org/ci/2",
            published_at=None,
            quote="Verified quote for Doc Two",
        )
    )
    session.commit()

    ci_data = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "出口瓷砖到科特迪瓦怎么办理"},
    ).json()["data"]
    ci_by_title = {c["title"]: c["unverified_source_note"] for c in ci_data["facts"][0]["citations"]}
    assert ci_by_title["Doc One"] is not None and "未能直接复核" in ci_by_title["Doc One"]
    assert ci_by_title["Doc Two"] is None


def test_mixed_realtime_boundaries_and_compare_transit_notes(
    seeded_client: TestClient,
) -> None:
    # 1. Mixed real-time + compliance landing in needs_clarification includes realtime boundary
    clarify_res = seeded_client.post(
        "/api/v1/decision-assistant",
        json={"mode": "single", "question": "拉各斯塞港延误会影响 SONCAP 证书清关吗？"},
    )
    assert clarify_res.status_code == 200
    clarify_data = clarify_res.json()["data"]
    assert clarify_data["status"] == "needs_clarification"
    clarify_boundaries = " ".join(clarify_data["applicability_scope"]["boundaries"])
    assert "实时港况" in clarify_boundaries

    # 2. Compare mode with 2 countries + transit_port avoids destination-unconfirmed wording
    cmp_transit_res = seeded_client.post(
        "/api/v1/decision-assistant",
        json={
            "mode": "compare",
            "question": "经蒙巴萨对比肯尼亚和乌干达的 PVoC 要求，今天蒙巴萨堵港吗？",
            "conditions": {"compare_countries": ["KE", "UG"]},
        },
    )
    assert cmp_transit_res.status_code == 200
    cmp_data = cmp_transit_res.json()["data"]
    transit_text = " ".join(cmp_data["applicability_scope"]["transit_notes"])
    assert "Mombasa" in transit_text
    assert "在明确是本地清关还是过境转运至内陆邻国前" not in transit_text
    assert "实时港况" in " ".join(cmp_data["applicability_scope"]["boundaries"])
