"""Decision Assistant pipeline service (Stages 1-5: extraction, retrieval, verification, LLM & validation)."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy.orm import Session

from ..core.clock import Clock
from ..core.config import Settings
from ..schemas.decision_assistant import (
    COMPARISON_DIMENSIONS,
    ApplicabilityScope,
    ChecklistItem,
    ChecklistRequirementType,
    ComparisonCell,
    ComparisonCellStatus,
    ComparisonDimension,
    ComparisonRow,
    DecisionAssistantData,
    DecisionAssistantRequest,
    DecisionCitation,
    DecisionConditionsInput,
    DecisionFact,
    DecisionMeta,
    DegradedReason,
    OpenQuestion,
)
from ..schemas.dto import CountryOut, SourceRecord
from .decision_extraction import ExtractedContext, extract_context
from .decision_llm import (
    DecisionLLMClient,
    DecisionLLMError,
    DecisionLLMTimeoutError,
    DecisionLLMUpstreamError,
)
from .decision_privacy import build_system_prompt, build_user_payload
from .decision_retrieval import VerifiedCandidate, build_citation, retrieve_for_country

_DISCLAIMER = (
    "本助手仅基于知识库当前已公开且经结构化核验的条目提供合规线索，不构成法律意见、官方放行结论或实时港况预测；"
    "实际装船与清关前请向进口国官方监管机构、海关或授权检验机构核实。"
)

_MARKDOWN_FENCE_RE = re.compile(r"^```(?:json|JSON)?[ \t]*\r?\n?([\s\S]*?)\r?\n?```\s*$")
_HTML_INJECTION_RE = re.compile(
    r"<\s*/?\s*(?:script|iframe|object|embed|svg|img|div|span|a|style|link|meta|form|input)\b|\bon[a-z]+\s*=",
    re.IGNORECASE,
)
_ISO2_RE = re.compile(r"^[A-Z]{2}$")

_REVIEW_DENIAL_PHRASES: tuple[str, ...] = (
    "已直接复核",
    "原文已核实",
    "已核实原文",
    "来源已核实",
    "原文均已核实",
    "已全部直接复核",
    "均已直接复核",
    "全部来源已直接核验",
    "全部已直接复核",
    "无需复核",
    "无需再核实",
    "可直接装船",
    "直接安排装船",
    "可以放心装船",
    "到港再补证即可",
    "到港后补办即可",
)
_SHIPMENT_CLEARANCE_PHRASES: tuple[str, ...] = (
    "可直接装船",
    "直接安排装船",
    "到港再补证即可",
    "到港后补办即可",
)
_RANKING_FORBIDDEN_PHRASES: tuple[str, ...] = (
    "更便宜",
    "最便宜",
    "成本更低",
    "费用更低",
    "门槛更低",
    "更容易通过",
    "更值得进入",
    "推荐优先",
    "市场机会总分",
    "机会总分",
    "综合评分",
    "综合得分",
    "推荐指数",
    "总分",
    "排名第",
    "胜出",
)
_FALSE_FREE_COST_RE = re.compile(r"(?:(?<![\d.])0(?:\.0+)?\s*(?:美元|元)|免收费|免费)")
_NEGATED_FREE_COST_RE = re.compile(
    r"(?:不代表|并非|并不是|不意味着|不等同于)\s*(?:(?<![\d.])0(?:\.0+)?\s*(?:美元|元)|免收费|免费)"
)


def _contains_false_free_cost_claim(text: str) -> bool:
    stripped = _NEGATED_FREE_COST_RE.sub("", text)
    return bool(_FALSE_FREE_COST_RE.search(stripped))


# 金额/费率必须能在所引条目的结构化字段或原文中找到同一数字，防止模型推算或编造费用。
_CURRENCY_WORDS = r"(?:美元|美金|USD|US\$|\$|人民币|元|先令|KES|KSh|Ksh|奈拉|NGN|₦|塞地|GHS|GH₵|UGX|TZS|ZAR|兰特|欧元|EUR)"
_NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
_AMOUNT_AFTER_RE = re.compile(_NUMBER + r"\s*(?:" + _CURRENCY_WORDS[3:-1] + r"|%|％)")
_AMOUNT_BEFORE_RE = re.compile(r"(?:USD|US\$|\$|KES|KSh|Ksh|NGN|₦|GHS|GH₵|UGX|TZS|ZAR|EUR)\s*" + _NUMBER)


def _extract_amount_numbers(text: str) -> set[str]:
    numbers: set[str] = set()
    for pattern in (_AMOUNT_AFTER_RE, _AMOUNT_BEFORE_RE):
        for match in pattern.finditer(text):
            numbers.add(match.group(1).replace(",", "").rstrip("."))
    return numbers


def _candidate_corpus(candidates: list[VerifiedCandidate]) -> str:
    parts: list[str] = []
    for cand in candidates:
        detail = cand.detail
        parts.extend(
            str(value)
            for value in (detail.cost, detail.duration, detail.summary, detail.body_md, detail.scope)
            if value
        )
        parts.extend(f"{step.title} {step.detail}" for step in detail.steps)
        parts.extend(detail.pitfalls)
        parts.extend(src.quote for src in detail.sources if src.quote)
    return "\n".join(parts).replace(",", "")


def _number_in_corpus(number: str, corpus: str) -> bool:
    return re.search(rf"(?<![\d.]){re.escape(number)}(?!\d)(?!\.\d)", corpus) is not None


def _assert_amounts_grounded(text: str, candidates: list[VerifiedCandidate], where: str) -> None:
    numbers = _extract_amount_numbers(text)
    if not numbers:
        return
    corpus = _candidate_corpus(candidates)
    missing = sorted(n for n in numbers if not _number_in_corpus(n, corpus))
    if missing:
        raise _CitationValidationError(f"Ungrounded amount(s) in {where}: {missing}")


class _InvalidModelOutputError(Exception):
    """Raised when Stage 5 schema/JSON/HTML checks fail."""


class _CitationValidationError(Exception):
    """Raised when Stage 5 citation ownership/country/compliance checks fail."""


def _non_empty_str(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("必须为字符串")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("字符串不能为空")
    return cleaned


class _LLMCitationRef(BaseModel):
    model_config = ConfigDict(extra="ignore")

    entry_slug: str
    source_id: int

    @field_validator("entry_slug", mode="before")
    @classmethod
    def _check_slug(cls, value: object) -> str:
        return _non_empty_str(value)

    @field_validator("source_id", mode="before")
    @classmethod
    def _check_source_id(cls, value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("source_id 必须为整数")
        return value


class _LLMFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statement: str
    country_code: str
    citations: list[_LLMCitationRef] = Field(default_factory=list)

    @field_validator("statement", mode="before")
    @classmethod
    def _check_stmt(cls, value: object) -> str:
        return _non_empty_str(value)

    @field_validator("country_code", mode="before")
    @classmethod
    def _check_country(cls, value: object) -> str:
        code = _non_empty_str(value).upper()
        if not _ISO2_RE.match(code):
            raise ValueError("country_code 必须为 2 位 ISO 代码")
        return code


class _LLMOpenQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    question: str
    why_it_matters: str

    @field_validator("key", "question", "why_it_matters", mode="before")
    @classmethod
    def _check_fields(cls, value: object) -> str:
        return _non_empty_str(value)


class _LLMChecklistItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order: int = 1
    action: str
    owner: str
    evidence_needed: str
    blocks_next_step: str
    requirement_type: ChecklistRequirementType
    country_code: str
    citations: list[_LLMCitationRef] = Field(default_factory=list)

    @field_validator("action", "owner", "evidence_needed", "blocks_next_step", mode="before")
    @classmethod
    def _check_texts(cls, value: object) -> str:
        return _non_empty_str(value)

    @field_validator("country_code", mode="before")
    @classmethod
    def _check_country(cls, value: object) -> str:
        code = _non_empty_str(value).upper()
        if not _ISO2_RE.match(code):
            raise ValueError("country_code 必须为 2 位 ISO 代码")
        return code


class _LLMComparisonCell(BaseModel):
    model_config = ConfigDict(extra="forbid")

    country_code: str
    summary: str
    status: ComparisonCellStatus
    citations: list[_LLMCitationRef] = Field(default_factory=list)

    @field_validator("country_code", mode="before")
    @classmethod
    def _check_country(cls, value: object) -> str:
        code = _non_empty_str(value).upper()
        if not _ISO2_RE.match(code):
            raise ValueError("country_code 必须为 2 位 ISO 代码")
        return code

    @field_validator("summary", mode="before")
    @classmethod
    def _check_summary(cls, value: object) -> str:
        return _non_empty_str(value)


class _LLMComparisonRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: ComparisonDimension
    cells: list[_LLMComparisonCell]


class _LLMDecisionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline_recommendation: str
    applicability_summary: str
    facts: list[_LLMFact] = Field(default_factory=list)
    open_questions: list[_LLMOpenQuestion] = Field(default_factory=list, max_length=2)
    checklist: list[_LLMChecklistItem] = Field(default_factory=list)
    comparison_rows: list[_LLMComparisonRow] = Field(default_factory=list)

    @field_validator("headline_recommendation", "applicability_summary", mode="before")
    @classmethod
    def _check_headers(cls, value: object) -> str:
        return _non_empty_str(value)


def _unique_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _infer_owner(title: str, detail: str) -> str:
    combined = f"{title} {detail}"
    if "进口商" in combined and "出口商" not in combined:
        return "进口商 / 目的国清关代理"
    if "授权" in combined and ("机构" in combined or "代理" in combined):
        return "出口商 / 授权检验机构"
    if "制造商" in combined:
        return "出口商 / 制造商"
    return "出口商 / 业务与跟单负责人"


def _infer_evidence(title: str, detail: str) -> str:
    combined = f"{title} {detail}"
    if "CoC" in combined or "证书" in combined:
        return "装运前签发的 CoC / 合格评定证书及最终商业发票"
    if "ICC" in combined or "ePortal" in combined:
        return "ePortal 申报回执及进口清关证书（ICC）"
    if "SONCAP" in combined or "Form M" in combined or "PAAR" in combined:
        return "PC / SC（SONCAP）证书、Form M 及 PAAR 电子文件"
    if "HS" in combined or "清单" in combined or "标准" in combined:
        return "产品 HS 编码核定记录与适用标准清单对照结果"
    if "检验" in combined or "测试" in combined or "RFC" in combined:
        return "RFC 申请表、形式发票、测试报告及验货记录"
    return f"完成“{title}”对应的书面凭据或机构回执"


def _infer_blocks_next_step(order: int, title: str, detail: str) -> str:
    combined = f"{title} {detail}"
    if order == 1 or "清单" in combined or "标准" in combined or "范围" in combined:
        return "影响是否需要办理装运前检验及后续订舱路线选择"
    if "机构" in combined or "路线" in combined:
        return "影响检验申请受理、排期与出证窗口"
    if "CoC" in combined or "装运前" in combined or "证书" in combined:
        return "未完成前不应确认装船，否则目的港清关可能受阻或被拒收"
    if "清关" in combined or "ICC" in combined or "提货" in combined:
        return "影响货物抵达目的港后的海关放行与提离港区"
    return "影响下一阶段单证衔接与装运节点推进"


def _infer_requirement_type(
    candidate: VerifiedCandidate,
    title: str,
    detail: str,
) -> ChecklistRequirementType:
    if candidate.review_state == "due":
        return "recommended_verify"
    combined = f"{title} {detail}"
    if any(cue in combined for cue in ("是否", "适用时", "豁免", "取决于", "另行确认", "核对")):
        return "conditional"
    if candidate.unverified_notes_by_source_id:
        return "recommended_verify"
    return "official_required"


def _review_warning_for_candidate(candidate: VerifiedCandidate) -> str | None:
    if candidate.review_state == "due":
        return "待复核：该条目已到复核周期（due），不能作为执行关键装运步骤的唯一依据，请在执行前核对最新官方来源。"
    if candidate.review_state == "expired":
        return "仅作历史说明：该条目已失效（expired），不可作为当前装运或清关依据。"
    return None


def _build_fact_for_candidate(candidate: VerifiedCandidate) -> DecisionFact:
    detail = candidate.detail
    cost_str = detail.cost if detail.cost is not None else "官方来源未说明"
    duration_str = detail.duration if detail.duration is not None else "官方来源未说明"
    pitfall_note = f" 常见风险提示：{'；'.join(detail.pitfalls[:2])}" if detail.pitfalls else ""
    statement = (
        f"【{detail.title}】{detail.summary} "
        f"适用范围：{detail.scope} "
        f"官方费用说明：{cost_str}；官方办理周期：{duration_str}。"
        f"{pitfall_note}"
    ).strip()
    citations = [build_citation(candidate, src) for src in detail.sources]
    return DecisionFact(
        statement=statement,
        country_code=candidate.country_code,
        review_warning=_review_warning_for_candidate(candidate),
        citations=citations,
    )


def _build_open_questions(
    extraction: ExtractedContext,
    *,
    has_unrecorded_country: bool = False,
) -> list[OpenQuestion]:
    questions: list[OpenQuestion] = []
    if extraction.hs_code is None:
        questions.append(
            OpenQuestion(
                key="hs_code",
                question=f"请补充拟出口{extraction.product or '建材'}的准确 HS 编码、材质规格及用途。",
                why_it_matters="各国强制认证与进口清关清单以具体 HS 编码和产品技术规范界定是否受管，不能仅凭“建材”名称判定。",
            )
        )
    if extraction.certificate_status in (None, "missing_or_deferred"):
        questions.append(
            OpenQuestion(
                key="certificate_status",
                question="请确认目前是否已向授权机构提交检验申请（或已取得产品测试报告/进口商前置登记单证）？",
                why_it_matters="多数非洲目的国强制要求在装船前取得合格证书（如 CoC/SONCAP），到港后通常无法直接补办或可能面临罚没/退运。",
            )
        )
    if has_unrecorded_country and len(questions) < 2:
        questions.append(
            OpenQuestion(
                key="official_verification",
                question="请确认进口商当地清关代理是否已向目的国海关/标准局确认最新进口准入清单与前置单证？",
                why_it_matters="当前知识库暂无该国公开条目，需以目的国官方机构书面答复为准，不能借用邻国规则。",
            )
        )
    return questions[:2]


def _build_verification_checklist_items(
    usable: list[VerifiedCandidate],
    country_code: str,
    start_order: int,
) -> list[ChecklistItem]:
    items: list[ChecklistItem] = []
    order = start_order
    for candidate in usable:
        unverified_sources = [
            src
            for src in candidate.detail.sources
            if src.id in candidate.unverified_notes_by_source_id
        ]
        if candidate.review_state == "due":
            cits = [build_citation(candidate, src) for src in candidate.detail.sources]
            items.append(
                ChecklistItem(
                    order=order,
                    action=f"核对《{candidate.detail.title}》最新官方修订公告（当前条目已到复核周期 due）",
                    owner="出口合规负责人 / 进口商",
                    evidence_needed="官方标准局或海关最新生效公告及有效受管清单截图/确认函",
                    blocks_next_step="确认当前监管范围、流程与费用是否发生变更，切勿将待复核条目作唯一装船依据",
                    requirement_type="recommended_verify",
                    country_code=country_code,
                    citations=cits,
                )
            )
            order += 1
        elif unverified_sources:
            cits = [build_citation(candidate, src) for src in unverified_sources]
            titles = "、".join(f"《{src.title}》" for src in unverified_sources[:2])
            items.append(
                ChecklistItem(
                    order=order,
                    action=f"向发布机构直接核实未能直接复核的来源原文：{titles}",
                    owner="出口合规负责人 / 授权检验机构对接人",
                    evidence_needed="发布机构官网最新可访问原文或书面核验回执",
                    blocks_next_step="避免依赖未完成直接下载/官网核验的来源细节作出放行或豁免判断",
                    requirement_type="recommended_verify",
                    country_code=country_code,
                    citations=cits,
                )
            )
            order += 1
    return items


def _build_checklist_from_candidates(
    usable: list[VerifiedCandidate],
    country_code: str,
) -> list[ChecklistItem]:
    items: list[ChecklistItem] = []
    order = 1
    for candidate in usable:
        citations = [build_citation(candidate, src) for src in candidate.detail.sources]
        if not candidate.detail.steps:
            req_type: ChecklistRequirementType = (
                "recommended_verify"
                if (candidate.review_state == "due" or candidate.unverified_notes_by_source_id)
                else "conditional"
            )
            items.append(
                ChecklistItem(
                    order=order,
                    action=f"核对《{candidate.detail.title}》适用范围：{candidate.detail.scope}",
                    owner="出口商 / 合规负责人",
                    evidence_needed="产品 HS 编码核定记录及目的国官方适用范围确认",
                    blocks_next_step="确认本批建材是否受该条目制度监管及前置出证要求",
                    requirement_type=req_type,
                    country_code=country_code,
                    citations=citations,
                )
            )
            order += 1
            continue

        for step in candidate.detail.steps:
            items.append(
                ChecklistItem(
                    order=order,
                    action=f"{step.title}：{step.detail}",
                    owner=_infer_owner(step.title, step.detail),
                    evidence_needed=_infer_evidence(step.title, step.detail),
                    blocks_next_step=_infer_blocks_next_step(order, step.title, step.detail),
                    requirement_type=_infer_requirement_type(candidate, step.title, step.detail),
                    country_code=country_code,
                    citations=citations,
                )
            )
            order += 1

    extra_verify = _build_verification_checklist_items(usable, country_code, order)
    items.extend(extra_verify)
    return items


def _build_transit_notes(extraction: ExtractedContext) -> list[str]:
    notes: list[str] = []
    if extraction.mode == "compare" and len(extraction.compare_countries) == 2:
        if extraction.transit_port:
            port_country = extraction.transit_country
            port_country_disp = (
                extraction.country_display(port_country) if port_country else "对应港口所在国"
            )
            notes.append(
                f"已识别提及港口 {extraction.transit_port}（位于 {port_country_disp}）；在双国对比模式下，目的港不等于最终进口清关国，"
                "若经第三国港口过境转运，仍须以最终进口国合规规则为准，并另行核实过境转关单证。"
            )
        elif extraction.transit_country:
            notes.append(
                f"已识别提及过境国 {extraction.country_display(extraction.transit_country)}；在双国对比模式下，"
                "仍须以各自最终进口国合规规则为准，并另行核实过境转关单证。"
            )
        return notes

    if extraction.transit_port and extraction.destination_country is None:
        port_country = extraction.transit_country
        port_country_disp = (
            extraction.country_display(port_country) if port_country else "对应港口所在国"
        )
        notes.append(
            f"已识别交货/中转港为 {extraction.transit_port}（位于 {port_country_disp}），但目的港本身不等于最终进口清关国。"
            "在明确是本地清关还是过境转运至内陆邻国前，不能直接套用港口国的内销监管规则，也不代表过境环节无监管或单证要求。"
        )
    elif (
        extraction.transit_port
        and extraction.transit_country
        and extraction.destination_country
        and extraction.transit_country != extraction.destination_country
    ):
        notes.append(
            f"识别到货物经 {extraction.transit_port}（{extraction.country_display(extraction.transit_country)}）过境/转运至最终进口国 "
            f"{extraction.country_display(extraction.destination_country)}。本结果严格按最终进口国规则检索，不把过境港所在国的本地内销规则直接套用给最终进口国，"
            "同时不据此断言过境环节无单证或监管要求，过境放行/转关单证请与承运人及过境清关代理核实。"
        )
    elif (
        extraction.transit_country
        and extraction.destination_country
        and extraction.transit_country != extraction.destination_country
    ):
        notes.append(
            f"识别到货物经 {extraction.country_display(extraction.transit_country)} 过境/转运至最终进口国 "
            f"{extraction.country_display(extraction.destination_country)}。本结果严格按最终进口国规则检索，不把过境国本地内销规则直接套用给最终进口国，"
            "同时不据此断言过境环节无单证或监管要求，过境放行/转关单证请与承运人及过境清关代理核实。"
        )
    return notes


def _append_realtime_boundary(boundaries: list[str], extraction: ExtractedContext) -> None:
    if extraction.realtime_reasons:
        msg = "首版不提供实时港况、船位、实时天气或运价预测；相关动态船期/拥堵请向承运人或码头代理另行核实。"
        if msg not in boundaries:
            boundaries.append(msg)


def _degraded_reason_label(degraded_reason: DegradedReason | None) -> str:
    labels = {
        "missing_api_key": "未配置模型密钥",
        "llm_timeout": "模型请求超时",
        "llm_upstream_error": "模型服务暂不可用",
        "invalid_model_output": "模型输出格式不符合契约，已自动退回原文检索结果",
        "citation_validation_failed": "模型引用或合规边界校验未通过，已拦截并退回核验后的原文检索结果",
    }
    return labels.get(degraded_reason or "", "模型未参与生成")


def _run_realtime_boundary(
    extraction: ExtractedContext,
    request_id: str,
) -> DecisionAssistantData:
    return DecisionAssistantData(
        mode=extraction.mode,
        status="insufficient_evidence",
        degraded_reason=None,
        headline_recommendation=(
            "首版决策助手不提供实时港口拥堵、实时天气、船位跟踪或运价预测，暂无法判断是否堵港或建议改港；"
            "请直接向船公司、货代或目的港码头代理核实当前实时靠泊与作业状态。"
        ),
        known_conditions=extraction.known_conditions,
        applicability_scope=ApplicabilityScope(
            summary="问题属于实时港口拥堵/船期/气象/运价等动态运营信息，超出首版知识库合规依据范围。",
            countries=[],
            transit_notes=[],
            review_warnings=[],
            source_limitations=[],
            boundaries=[
                "首版明确不做：船位跟踪、实时天气、实时港口拥堵与运价预测。",
                "门户首页展示的港口拥堵标签或延误天数仅为静态参考文案，不代表今日实时港况，也不可作为改港或合规依据。",
            ],
        ),
        facts=[],
        open_questions=[],
        checklist=[],
        comparison_rows=[],
        meta=DecisionMeta(
            request_id=request_id,
            candidate_count=0,
            llm_used=False,
            disclaimer=_DISCLAIMER,
        ),
    )


def _run_needs_clarification_single(
    extraction: ExtractedContext,
    request_id: str,
) -> DecisionAssistantData:
    transit_notes = _build_transit_notes(extraction)
    port_text = (
        f"经 {extraction.transit_port} 港交货"
        if extraction.transit_port
        else "目的港/过境安排"
    )
    if extraction.transit_port and extraction.transit_country == "KE":
        dest_question = (
            f"请进口商书面确认：本批货物是在肯尼亚（KE）本地清关，"
            f"还是经 {extraction.transit_port} 港过境转运至乌干达（UG）、卢旺达（RW）等内陆最终进口国？"
        )
    elif extraction.transit_port:
        dest_question = (
            f"请进口商书面确认：本批货物是在港口所在国清关，还是经 {extraction.transit_port} 港过境至其他最终进口国？"
        )
    else:
        dest_question = "请确认本批货物的最终进口清关国家（2 位国家代码或国家名称）。"

    open_questions = [
        OpenQuestion(
            key="destination_country",
            question=dest_question,
            why_it_matters="目的港（如蒙巴萨）不等于最终进口国；不同目的国适用独立的装运前合格评定与清关规则，不能混用。",
        ),
        OpenQuestion(
            key="product_and_certificate",
            question=(
                f"请补充{extraction.product or '建材'}的具体规格、用途或 HS 编码，"
                "以及目前是否已向授权检验机构申请或取得装运前证书？"
            ),
            why_it_matters="产品是否受管取决于具体 HS 编码与目的国强制清单；且大多数非洲合规方案要求装船前出证而非到港后补证。",
        ),
    ]
    checklist = [
        ChecklistItem(
            order=1,
            action="向进口商书面确认最终进口清关国家（本地清关 vs 过境转运）",
            owner="出口业务员 / 进口商",
            evidence_needed="进口商书面确认邮件或合同最终目的国条款",
            blocks_next_step="确定适用哪一国的强制准入与清关监管规则",
            requirement_type="recommended_verify",
            country_code="",
            citations=[],
        ),
        ChecklistItem(
            order=2,
            action=f"整理{extraction.product or '建材'}的产品规格、用途与 HS 编码归类资料",
            owner="出口商 / 关务单证员",
            evidence_needed="产品说明书、规格清单及预归类 HS 编码",
            blocks_next_step="核定是否落入目的国强制标准或 PVoC/SONCAP 受管清单",
            requirement_type="recommended_verify",
            country_code="",
            citations=[],
        ),
        ChecklistItem(
            order=3,
            action="在最终进口国与装运前证书要求确认前，暂缓向货代确认最终装船订舱",
            owner="出口跟单员 / 合规负责人",
            evidence_needed="最终进口国检索结果及授权机构书面适用性确认",
            blocks_next_step="避免出现未办装运前证书即出运导致的到港拒关或罚款风险",
            requirement_type="recommended_verify",
            country_code="",
            citations=[],
        ),
    ]
    clarification_boundaries = [
        "最终清关国未确认前，不能将过境港所在国的规则套用为最终清关规则。",
        "装运前核验要求未排除前，不得以客户口头承诺“到港再补证”作为装船依据。",
    ]
    _append_realtime_boundary(clarification_boundaries, extraction)

    return DecisionAssistantData(
        mode=extraction.mode,
        status="needs_clarification",
        degraded_reason=None,
        headline_recommendation=(
            f"建议：可以先准备产品与贸易基础资料；在最终清关国（{port_text}）和产品监管范围未确认前，"
            "暂缓让货代确认装船（不建议“先装船、到港再补证”）。"
        ),
        known_conditions=extraction.known_conditions,
        applicability_scope=ApplicabilityScope(
            summary="尚未确认最终进口清关国，暂不输出针对特定国家的肯定装运判断。",
            countries=[],
            transit_notes=transit_notes,
            review_warnings=[],
            source_limitations=[],
            boundaries=clarification_boundaries,
        ),
        facts=[],
        open_questions=open_questions[:2],
        checklist=checklist,
        comparison_rows=[],
        meta=DecisionMeta(
            request_id=request_id,
            candidate_count=0,
            llm_used=False,
            disclaimer=_DISCLAIMER,
        ),
    )


def _strip_single_markdown_fence(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if not cleaned:
        raise _InvalidModelOutputError("Empty model output")
    if cleaned.startswith("```"):
        match = _MARKDOWN_FENCE_RE.match(cleaned)
        if not match:
            raise _InvalidModelOutputError("Malformed markdown fence in model output")
        cleaned = match.group(1).strip()
        if "```" in cleaned:
            raise _InvalidModelOutputError("Unexpected nested fence in model output")
    return cleaned


def _contains_html_markup(text: str) -> bool:
    return bool(_HTML_INJECTION_RE.search(text))


def _assert_no_html_in_model_output(parsed: _LLMDecisionOutput) -> None:
    texts = [parsed.headline_recommendation, parsed.applicability_summary]
    for fact in parsed.facts:
        texts.append(fact.statement)
    for oq in parsed.open_questions:
        texts.extend([oq.key, oq.question, oq.why_it_matters])
    for item in parsed.checklist:
        texts.extend([item.action, item.owner, item.evidence_needed, item.blocks_next_step])
    for row in parsed.comparison_rows:
        for cell in row.cells:
            texts.append(cell.summary)
    if any(_contains_html_markup(t) for t in texts):
        raise _InvalidModelOutputError("HTML tags or event handlers are forbidden in model output")


def _parse_llm_output(
    raw_output: str,
    *,
    mode: str,
    target_countries: list[str],
) -> _LLMDecisionOutput:
    json_str = _strip_single_markdown_fence(raw_output)
    try:
        raw_obj = json.loads(json_str)
    except json.JSONDecodeError as exc:
        raise _InvalidModelOutputError("Model output is not valid JSON") from exc
    if not isinstance(raw_obj, dict):
        raise _InvalidModelOutputError("Model output must be a JSON object")

    try:
        parsed = _LLMDecisionOutput.model_validate(raw_obj)
    except ValidationError as exc:
        raise _InvalidModelOutputError("Model output failed Pydantic validation") from exc

    _assert_no_html_in_model_output(parsed)

    if mode != "compare":
        if parsed.comparison_rows:
            raise _InvalidModelOutputError("comparison_rows must be empty outside compare mode")
        if not parsed.facts:
            raise _InvalidModelOutputError("facts cannot be empty when usable candidates exist")
        if mode == "checklist" and not parsed.checklist:
            raise _InvalidModelOutputError("checklist cannot be empty in checklist mode")
    else:
        if len(parsed.comparison_rows) != len(COMPARISON_DIMENSIONS):
            raise _InvalidModelOutputError("compare mode must include all 5 dimensions")
        dims = [r.dimension for r in parsed.comparison_rows]
        if set(dims) != set(COMPARISON_DIMENSIONS) or len(dims) != len(set(dims)):
            raise _InvalidModelOutputError("compare mode dimensions invalid or duplicated")
        expected_set = set(target_countries)
        for row in parsed.comparison_rows:
            cell_codes = [c.country_code for c in row.cells]
            if len(cell_codes) != 2 or set(cell_codes) != expected_set:
                raise _InvalidModelOutputError("each comparison row must cover both target countries")

    return parsed


def _build_allowed_source_map(
    candidates: list[VerifiedCandidate],
) -> dict[tuple[str, int], tuple[VerifiedCandidate, SourceRecord]]:
    mapping: dict[tuple[str, int], tuple[VerifiedCandidate, SourceRecord]] = {}
    for cand in candidates:
        if cand.review_state == "draft":
            continue
        for src in cand.detail.sources:
            mapping[(cand.detail.slug, src.id)] = (cand, src)
    return mapping


def _resolve_citations(
    refs: list[_LLMCitationRef],
    *,
    allowed_sources: dict[tuple[str, int], tuple[VerifiedCandidate, SourceRecord]],
    expected_country: str,
    target_countries: set[str],
    allow_expired: bool,
) -> list[tuple[VerifiedCandidate, SourceRecord]]:
    if expected_country not in target_countries:
        raise _CitationValidationError(f"Unexpected target country: {expected_country}")
    resolved: list[tuple[VerifiedCandidate, SourceRecord]] = []
    seen_pairs: set[tuple[str, int]] = set()
    for ref in refs:
        key = (ref.entry_slug, ref.source_id)
        if key not in allowed_sources:
            raise _CitationValidationError(f"Unknown or draft citation: {key}")
        cand, src = allowed_sources[key]
        if cand.country_code != expected_country:
            raise _CitationValidationError(
                f"Cross-country citation mismatch: {cand.country_code} != {expected_country}"
            )
        if not allow_expired and cand.review_state == "expired":
            raise _CitationValidationError(f"Expired citation disallowed here: {key}")
        if key not in seen_pairs:
            seen_pairs.add(key)
            resolved.append((cand, src))
    return resolved


def _validate_and_backfill_single_or_checklist(
    *,
    parsed: _LLMDecisionOutput,
    extraction: ExtractedContext,
    usable: list[VerifiedCandidate],
    all_candidates: list[VerifiedCandidate],
    request_id: str,
    redaction_boundaries: list[str],
) -> DecisionAssistantData:
    country_code = extraction.destination_country
    assert country_code is not None
    country_name = extraction.country_names.get(country_code, country_code)
    country_disp = extraction.country_display(country_code)

    allowed_sources = _build_allowed_source_map(all_candidates)
    target_set = {country_code}
    has_due = any(c.review_state == "due" for c in usable)
    has_unverified = any(bool(c.unverified_notes_by_source_id) for c in usable)
    expired_only = [c for c in all_candidates if c.review_state == "expired"]

    # Check denial of review limits or premature shipment clearance
    texts_to_check = [parsed.headline_recommendation, parsed.applicability_summary]
    texts_to_check.extend(f.statement for f in parsed.facts)
    for item in parsed.checklist:
        texts_to_check.extend((item.action, item.owner, item.evidence_needed, item.blocks_next_step))
    for oq in parsed.open_questions:
        texts_to_check.extend((oq.question, oq.why_it_matters))
    combined_text = "\n".join(texts_to_check)
    if (has_due or has_unverified) and any(p in combined_text for p in _REVIEW_DENIAL_PHRASES):
        raise _CitationValidationError("Model denied due/unverified review limits")
    if (
        extraction.certificate_status == "missing_or_deferred"
        or extraction.shipment_stage == "before_shipment"
    ) and any(p in combined_text for p in _SHIPMENT_CLEARANCE_PHRASES):
        raise _CitationValidationError("Model recommended premature shipment without verification")

    # 收费条目（无论金额是否已知）都不允许被说成“免费/0 元”
    paid_null_slugs = {c.detail.slug for c in usable if c.detail.cost_kind == "paid"}
    if paid_null_slugs:
        has_any_free = any(c.detail.cost_kind == "free" for c in usable)
        if not has_any_free:
            if _contains_false_free_cost_claim(combined_text):
                raise _CitationValidationError(
                    "Model claimed free/zero cost for paid entry with unknown cost"
                )
        else:
            for raw_fact in parsed.facts:
                if any(ref.entry_slug in paid_null_slugs for ref in raw_fact.citations) and (
                    _contains_false_free_cost_claim(raw_fact.statement)
                ):
                    raise _CitationValidationError(
                        "Model claimed free/zero cost in fact for paid entry with unknown cost"
                    )
            for raw_item in parsed.checklist:
                item_text = "\n".join(
                    (
                        raw_item.action,
                        raw_item.owner,
                        raw_item.evidence_needed,
                        raw_item.blocks_next_step,
                    )
                )
                if (
                    not raw_item.citations
                    or any(ref.entry_slug in paid_null_slugs for ref in raw_item.citations)
                ) and _contains_false_free_cost_claim(item_text):
                    raise _CitationValidationError(
                        "Model claimed free/zero cost in checklist for paid entry with unknown cost"
                    )

    # 无出处金额：总述类文本对照全部可用候选，事实/清单对照各自所引条目
    _assert_amounts_grounded(
        "\n".join(
            [parsed.headline_recommendation, parsed.applicability_summary]
            + [t for oq in parsed.open_questions for t in (oq.question, oq.why_it_matters)]
        ),
        usable,
        "summary",
    )

    # Validate & backfill facts
    backfilled_facts: list[DecisionFact] = []
    has_usable_fact = False
    for raw_fact in parsed.facts:
        if not raw_fact.citations:
            raise _CitationValidationError("Every fact must include at least one citation")
        resolved = _resolve_citations(
            raw_fact.citations,
            allowed_sources=allowed_sources,
            expected_country=raw_fact.country_code,
            target_countries=target_set,
            allow_expired=True,
        )
        if any(cand.review_state in ("current", "due") for cand, _ in resolved):
            has_usable_fact = True
        _assert_amounts_grounded(raw_fact.statement, [cand for cand, _ in resolved], "fact")
        citations = [build_citation(cand, src) for cand, src in resolved]
        if any(cand.review_state == "due" for cand, _ in resolved):
            review_warning = _review_warning_for_candidate(
                next(cand for cand, _ in resolved if cand.review_state == "due")
            )
        elif all(cand.review_state == "expired" for cand, _ in resolved):
            review_warning = _review_warning_for_candidate(resolved[0][0])
        else:
            review_warning = None

        backfilled_facts.append(
            DecisionFact(
                statement=raw_fact.statement,
                country_code=raw_fact.country_code,
                review_warning=review_warning,
                citations=citations,
            )
        )

    if not has_usable_fact:
        raise _CitationValidationError("Facts must include at least one non-expired citation")

    # Validate & backfill checklist
    backfilled_checklist: list[ChecklistItem] = []
    if parsed.checklist:
        has_due_or_unverified_verify_item = False
        for idx, raw_item in enumerate(parsed.checklist, start=1):
            resolved = _resolve_citations(
                raw_item.citations,
                allowed_sources=allowed_sources,
                expected_country=raw_item.country_code,
                target_countries=target_set,
                allow_expired=False,
            )
            if raw_item.requirement_type in ("official_required", "conditional") and not resolved:
                raise _CitationValidationError(
                    "official_required/conditional checklist item requires >= 1 valid citation"
                )
            _assert_amounts_grounded(
                "\n".join(
                    (raw_item.action, raw_item.owner, raw_item.evidence_needed, raw_item.blocks_next_step)
                ),
                [cand for cand, _ in resolved] if resolved else usable,
                "checklist",
            )
            req_type: ChecklistRequirementType = raw_item.requirement_type
            if resolved and (
                any(cand.review_state == "due" for cand, _ in resolved)
                or all(src.id in cand.unverified_notes_by_source_id for cand, src in resolved)
            ):
                req_type = "recommended_verify"
            if req_type == "recommended_verify" and any(
                cand.review_state == "due" or src.id in cand.unverified_notes_by_source_id
                for cand, src in resolved
            ):
                has_due_or_unverified_verify_item = True

            backfilled_checklist.append(
                ChecklistItem(
                    order=idx,
                    action=raw_item.action,
                    owner=raw_item.owner,
                    evidence_needed=raw_item.evidence_needed,
                    blocks_next_step=raw_item.blocks_next_step,
                    requirement_type=req_type,
                    country_code=raw_item.country_code,
                    citations=[build_citation(cand, src) for cand, src in resolved],
                )
            )
        if (has_due or has_unverified) and not has_due_or_unverified_verify_item:
            backfilled_checklist.extend(
                _build_verification_checklist_items(
                    usable, country_code, len(backfilled_checklist) + 1
                )
            )
    else:
        backfilled_checklist = _build_checklist_from_candidates(usable, country_code)

    review_warnings: list[str] = []
    if has_due:
        review_warnings.append(
            "包含待复核（due）条目：虽未标为失效，但不能作为执行关键装运步骤的唯一依据，请在执行前核对最新官方公告。"
        )
    if expired_only:
        review_warnings.append("同时命中已失效（expired）历史条目，仅作背景参考，不作当前依据。")

    source_limitations = _unique_preserve(
        [note for c in usable for note in c.unverified_notes_by_source_id.values()]
    )

    boundaries = list(redaction_boundaries)
    if extraction.hs_code is None and extraction.product:
        boundaries.append(
            f"已识别产品“{extraction.product}”，但尚未提供 HS 编码；产品是否落入强制监管清单须按具体 HS 编码与最新官方清单逐项核定。"
        )
    if any(c.detail.cost is None or c.detail.duration is None for c in usable):
        boundaries.append(
            "部分条目未列出官方费用或办理周期（已标注“官方来源未说明”），不代表无需缴费或即时出证，请向授权机构询价确认。"
        )
    _append_realtime_boundary(boundaries, extraction)
    boundaries = _unique_preserve(boundaries)

    open_questions = [
        OpenQuestion(key=oq.key, question=oq.question, why_it_matters=oq.why_it_matters)
        for oq in parsed.open_questions[:2]
    ]

    return DecisionAssistantData(
        mode=extraction.mode,
        status="answered",
        degraded_reason=None,
        headline_recommendation=parsed.headline_recommendation,
        known_conditions=extraction.known_conditions,
        applicability_scope=ApplicabilityScope(
            summary=parsed.applicability_summary or f"已按最终进口国 {country_disp} 完成检索与证据核验。",
            countries=[CountryOut(code=country_code, name=country_name)],
            transit_notes=_build_transit_notes(extraction),
            review_warnings=review_warnings,
            source_limitations=source_limitations,
            boundaries=boundaries,
        ),
        facts=backfilled_facts,
        open_questions=open_questions,
        checklist=backfilled_checklist,
        comparison_rows=[],
        meta=DecisionMeta(
            request_id=request_id,
            candidate_count=len(all_candidates),
            llm_used=True,
            disclaimer=_DISCLAIMER,
        ),
    )


def _validate_and_backfill_compare(
    *,
    parsed: _LLMDecisionOutput,
    extraction: ExtractedContext,
    c1: str,
    c2: str,
    cand1: list[VerifiedCandidate],
    cand2: list[VerifiedCandidate],
    request_id: str,
    redaction_boundaries: list[str],
) -> DecisionAssistantData:
    all_candidates = cand1 + cand2
    usable_all = [c for c in all_candidates if c.review_state in ("current", "due")]
    usable_by_country: dict[str, list[VerifiedCandidate]] = {
        c1: [c for c in cand1 if c.review_state in ("current", "due")],
        c2: [c for c in cand2 if c.review_state in ("current", "due")],
    }
    has_cost_or_duration = {
        code: any(c.detail.cost is not None or c.detail.duration is not None for c in u_list)
        for code, u_list in usable_by_country.items()
    }
    allowed_sources = _build_allowed_source_map(all_candidates)
    target_set = {c1, c2}
    has_due = any(c.review_state == "due" for c in usable_all)
    has_unverified = any(bool(c.unverified_notes_by_source_id) for c in usable_all)

    # Anti-ranking / anti-scoring / anti-review-denial checks
    all_texts = [parsed.headline_recommendation, parsed.applicability_summary]
    all_texts.extend(f.statement for f in parsed.facts)
    for oq in parsed.open_questions:
        all_texts.extend((oq.question, oq.why_it_matters))
    for row in parsed.comparison_rows:
        all_texts.extend(cell.summary for cell in row.cells)
    combined_text = "\n".join(all_texts)

    if any(phrase in combined_text for phrase in _RANKING_FORBIDDEN_PHRASES):
        raise _CitationValidationError("Model emitted forbidden comparative scoring or ranking phrase")
    if (has_due or has_unverified) and any(p in combined_text for p in _REVIEW_DENIAL_PHRASES):
        raise _CitationValidationError("Model denied due/unverified review limits in compare mode")
    paid_null_cost_countries = {
        code
        for code, u_list in usable_by_country.items()
        if any(c.detail.cost_kind == "paid" for c in u_list)
    }
    if paid_null_cost_countries:
        if not any(c.detail.cost_kind == "free" for c in usable_all) and (
            _contains_false_free_cost_claim(parsed.headline_recommendation)
            or _contains_false_free_cost_claim(parsed.applicability_summary)
        ):
            raise _CitationValidationError("Model claimed free/zero cost for paid entry with unknown cost")
        for oq in parsed.open_questions:
            if _contains_false_free_cost_claim(oq.question) or _contains_false_free_cost_claim(
                oq.why_it_matters
            ):
                raise _CitationValidationError(
                    "Model claimed free/zero cost in open_questions for paid entry with unknown cost"
                )
        for raw_fact in parsed.facts:
            if raw_fact.country_code in paid_null_cost_countries and _contains_false_free_cost_claim(
                raw_fact.statement
            ):
                raise _CitationValidationError("Model claimed free/zero cost in fact for paid entry")
        for row in parsed.comparison_rows:
            for cell in row.cells:
                if cell.country_code in paid_null_cost_countries and _contains_false_free_cost_claim(
                    cell.summary
                ):
                    raise _CitationValidationError(
                        "Model claimed free/zero cost in comparison cell for paid entry"
                    )

    _assert_amounts_grounded(
        "\n".join(
            [parsed.headline_recommendation, parsed.applicability_summary]
            + [t for oq in parsed.open_questions for t in (oq.question, oq.why_it_matters)]
        ),
        usable_all,
        "compare summary",
    )

    # Validate & backfill facts
    backfilled_facts: list[DecisionFact] = []
    for raw_fact in parsed.facts:
        if not raw_fact.citations:
            raise _CitationValidationError("Every fact must include at least one citation")
        resolved = _resolve_citations(
            raw_fact.citations,
            allowed_sources=allowed_sources,
            expected_country=raw_fact.country_code,
            target_countries=target_set,
            allow_expired=True,
        )
        _assert_amounts_grounded(raw_fact.statement, [cand for cand, _ in resolved], "compare fact")
        if any(cand.review_state == "due" for cand, _ in resolved):
            review_warning = _review_warning_for_candidate(
                next(cand for cand, _ in resolved if cand.review_state == "due")
            )
        elif all(cand.review_state == "expired" for cand, _ in resolved):
            review_warning = _review_warning_for_candidate(resolved[0][0])
        else:
            review_warning = None

        backfilled_facts.append(
            DecisionFact(
                statement=raw_fact.statement,
                country_code=raw_fact.country_code,
                review_warning=review_warning,
                citations=[build_citation(cand, src) for cand, src in resolved],
            )
        )

    # Validate & backfill comparison_rows in canonical dimension and country order
    row_by_dim = {r.dimension: r for r in parsed.comparison_rows}
    n1 = extraction.country_names.get(c1, c1)
    n2 = extraction.country_names.get(c2, c2)
    name_map = {c1: n1, c2: n2}

    backfilled_rows: list[ComparisonRow] = []
    for dim in COMPARISON_DIMENSIONS:
        raw_row = row_by_dim[dim]
        cell_by_code = {cell.country_code: cell for cell in raw_row.cells}
        ordered_cells: list[ComparisonCell] = []

        for code in (c1, c2):
            raw_cell = cell_by_code[code]
            country_usable = usable_by_country[code]
            resolved = _resolve_citations(
                raw_cell.citations,
                allowed_sources=allowed_sources,
                expected_country=code,
                target_countries=target_set,
                allow_expired=False,
            )
            # 单元格金额只能来自本格所引条目；不引用任何条目的单元格不得出现金额
            _assert_amounts_grounded(
                raw_cell.summary, [cand for cand, _ in resolved], f"compare cell {code}/{dim}"
            )

            if not country_usable:
                if raw_cell.status != "insufficient_data" or raw_cell.citations:
                    raise _CitationValidationError(
                        f"Country {code} lacks usable entries; cell must be insufficient_data with empty citations"
                    )
                if "资料不足" not in raw_cell.summary and "官方来源未说明" not in raw_cell.summary:
                    raise _CitationValidationError(
                        f"Country {code} lacks usable entries; summary must explicitly disclose 资料不足"
                    )
                final_status: ComparisonCellStatus = "insufficient_data"
                backfilled_cits: list[DecisionCitation] = []
            elif dim == "费用/周期" and not has_cost_or_duration[code]:
                if raw_cell.status != "insufficient_data":
                    raise _CitationValidationError(
                        f"Country {code} lacks cost/duration data; 费用/周期 status must be insufficient_data"
                    )
                if "资料不足" not in raw_cell.summary and "官方来源未说明" not in raw_cell.summary:
                    raise _CitationValidationError(
                        f"Country {code} lacks cost/duration data; summary must disclose 官方来源未说明 or 资料不足"
                    )
                final_status = "insufficient_data"
                backfilled_cits = [build_citation(cand, src) for cand, src in resolved]
            else:
                if raw_cell.status != "insufficient_data" and not resolved:
                    raise _CitationValidationError(
                        f"Non-insufficient_data cell for {code} ({dim}) must include >= 1 valid citation"
                    )
                backfilled_cits = [build_citation(cand, src) for cand, src in resolved]
                if raw_cell.status == "insufficient_data" and not backfilled_cits:
                    final_status = "insufficient_data"
                elif any(cand.review_state == "due" for cand, _ in resolved):
                    final_status = "due_review"
                elif any(cit.unverified_source_note for cit in backfilled_cits) or (
                    dim == "待核实项"
                    and any(c.unverified_notes_by_source_id for c in country_usable)
                ):
                    final_status = "unverified_source"
                else:
                    final_status = "supported"

            ordered_cells.append(
                ComparisonCell(
                    country_code=code,
                    country_name=name_map[code],
                    summary=raw_cell.summary,
                    status=final_status,
                    citations=backfilled_cits,
                )
            )
        backfilled_rows.append(ComparisonRow(dimension=dim, cells=ordered_cells))

    source_limitations = _unique_preserve(
        [note for c in usable_all for note in c.unverified_notes_by_source_id.values()]
    )
    review_warnings = (
        ["对比结果包含待复核（due）条目，关键装运决策前请核对最新官方来源。"]
        if has_due
        else []
    )
    compare_boundaries = list(redaction_boundaries)
    compare_boundaries.append(
        "仅作逐国客观规则列示，不进行优劣排名或打分评价；缺失费用或周期的格子标注为“官方来源未说明”或“资料不足”，不推算金额。"
    )
    _append_realtime_boundary(compare_boundaries, extraction)
    compare_boundaries = _unique_preserve(compare_boundaries)

    open_questions = [
        OpenQuestion(key=oq.key, question=oq.question, why_it_matters=oq.why_it_matters)
        for oq in parsed.open_questions[:2]
    ]

    return DecisionAssistantData(
        mode="compare",
        status="answered",
        degraded_reason=None,
        headline_recommendation=parsed.headline_recommendation,
        known_conditions=extraction.known_conditions,
        applicability_scope=ApplicabilityScope(
            summary=parsed.applicability_summary
            or f"逐国检索对比 {extraction.country_display(c1)} 与 {extraction.country_display(c2)}。",
            countries=[CountryOut(code=c1, name=n1), CountryOut(code=c2, name=n2)],
            transit_notes=_build_transit_notes(extraction),
            review_warnings=review_warnings,
            source_limitations=source_limitations,
            boundaries=compare_boundaries,
        ),
        facts=backfilled_facts,
        open_questions=open_questions,
        checklist=[],
        comparison_rows=backfilled_rows,
        meta=DecisionMeta(
            request_id=request_id,
            candidate_count=len(all_candidates),
            llm_used=True,
            disclaimer=_DISCLAIMER,
        ),
    )


def _build_deterministic_single_or_checklist(
    *,
    extraction: ExtractedContext,
    usable: list[VerifiedCandidate],
    expired_only: list[VerifiedCandidate],
    request_id: str,
    degraded_reason: DegradedReason | None = "missing_api_key",
    extra_boundaries: list[str] | None = None,
) -> DecisionAssistantData:
    country_code = extraction.destination_country
    assert country_code is not None
    country_name = extraction.country_names.get(country_code, country_code)
    country_disp = extraction.country_display(country_code)

    ordered_candidates = usable + expired_only
    candidate_count = len(ordered_candidates)
    transit_notes = _build_transit_notes(extraction)
    facts = [_build_fact_for_candidate(c) for c in ordered_candidates]

    review_warnings: list[str] = []
    has_due = any(c.review_state == "due" for c in usable)
    if has_due:
        review_warnings.append(
            "包含待复核（due）条目：虽未标为失效，但不能作为执行关键装运步骤的唯一依据，请在执行前核对最新官方公告。"
        )
    if expired_only:
        review_warnings.append("同时命中已失效（expired）历史条目，仅作背景参考，不作当前依据。")

    source_limitations = _unique_preserve(
        [note for c in usable for note in c.unverified_notes_by_source_id.values()]
    )

    boundaries: list[str] = list(extra_boundaries or [])
    boundaries.append(
        f"当前为纯检索降级模式（{_degraded_reason_label(degraded_reason)}），系统按检索命中顺序结构化呈现原文证据卡，不作未经核验的放行判断。"
    )
    if extraction.hs_code is None and extraction.product:
        boundaries.append(
            f"已识别产品“{extraction.product}”，但尚未提供 HS 编码；产品是否落入强制监管清单须按具体 HS 编码与最新官方清单逐项核定。"
        )
    if any(c.detail.cost is None or c.detail.duration is None for c in usable):
        boundaries.append(
            "部分条目未列出官方费用或办理周期（已标注“官方来源未说明”），不代表无需缴费或即时出证，请向授权机构询价确认。"
        )
    _append_realtime_boundary(boundaries, extraction)
    boundaries = _unique_preserve(boundaries)

    if extraction.certificate_status == "missing_or_deferred" or extraction.shipment_stage == "before_shipment":
        headline = (
            f"暂缓按“先装船、到港再补证”安排装船：已检索到 {country_disp} 的公开合规条目，"
            "请先对照下方原文证据核定产品是否受管，并确认装运前证书及前置进口申报要求。"
        )
    else:
        headline = (
            f"已检索到 {country_disp} 的公开合规条目（当前为纯检索模式）："
            "请对照下方原文证据、适用范围与核验日期逐项核实后再推进出货。"
        )
    if has_due:
        headline += "（注意：命中待复核条目，不能作为关键装运步骤的唯一依据。）"

    return DecisionAssistantData(
        mode=extraction.mode,
        status="retrieval_only",
        degraded_reason=degraded_reason,
        headline_recommendation=headline,
        known_conditions=extraction.known_conditions,
        applicability_scope=ApplicabilityScope(
            summary=f"已按最终进口国 {country_disp} 检索到 {len(usable)} 条当前/待复核公开条目。",
            countries=[CountryOut(code=country_code, name=country_name)],
            transit_notes=transit_notes,
            review_warnings=review_warnings,
            source_limitations=source_limitations,
            boundaries=boundaries,
        ),
        facts=facts,
        open_questions=_build_open_questions(extraction),
        checklist=_build_checklist_from_candidates(usable, country_code),
        comparison_rows=[],
        meta=DecisionMeta(
            request_id=request_id,
            candidate_count=candidate_count,
            llm_used=False,
            disclaimer=_DISCLAIMER,
        ),
    )


def _run_single_or_checklist_with_country(
    *,
    session: Session,
    clock: Clock,
    settings: Settings,
    extraction: ExtractedContext,
    raw_question: str,
    raw_conditions: DecisionConditionsInput,
    llm_client: DecisionLLMClient | None,
    request_id: str,
) -> DecisionAssistantData:
    country_code = extraction.destination_country
    assert country_code is not None
    country_name = extraction.country_names.get(country_code, country_code)
    country_disp = extraction.country_display(country_code)

    candidates = retrieve_for_country(
        session, clock, country_code, extraction, settings.decision_max_candidates
    )
    candidate_count = len(candidates)
    transit_notes = _build_transit_notes(extraction)

    # Case 1: No public entries at all (unrecorded country or draft-only) -> skip LLM
    if candidate_count == 0:
        empty_boundaries = [
            f"知识库当前无 {country_disp} 的公开条目（未公开草稿不作依据，亦不借用邻国规则或门户静态文案）。"
        ]
        _append_realtime_boundary(empty_boundaries, extraction)
        return DecisionAssistantData(
            mode=extraction.mode,
            status="insufficient_evidence",
            degraded_reason=None,
            headline_recommendation=(
                f"当前知识库暂无 {country_disp} 的公开合规条目，无法据此判断装运或清关条件；"
                "请直接向目的国官方监管机构、海关或授权检验机构核实，切勿借用邻国规则替代。"
            ),
            known_conditions=extraction.known_conditions,
            applicability_scope=ApplicabilityScope(
                summary=f"知识库未收录 {country_disp} 的公开有效条目，仅严格限定本国检索，不跨国借用邻国规则。",
                countries=[CountryOut(code=country_code, name=country_name)],
                transit_notes=transit_notes,
                review_warnings=[],
                source_limitations=[],
                boundaries=empty_boundaries,
            ),
            facts=[],
            open_questions=_build_open_questions(extraction, has_unrecorded_country=True),
            checklist=[
                ChecklistItem(
                    order=1,
                    action=f"向 {country_disp} 官方标准局、海关或授权第三方检验机构核实该国当前进口监管要求",
                    owner="出口合规负责人 / 进口商",
                    evidence_needed="目的国官方机构或授权检验机构针对该 HS 编码的书面回复",
                    blocks_next_step="确认是否存在强制装运前检验及清关前置单证",
                    requirement_type="recommended_verify",
                    country_code=country_code,
                    citations=[],
                )
            ],
            comparison_rows=[],
            meta=DecisionMeta(
                request_id=request_id,
                candidate_count=0,
                llm_used=False,
                disclaimer=_DISCLAIMER,
            ),
        )

    usable = [c for c in candidates if c.review_state in ("current", "due")]
    expired_only = [c for c in candidates if c.review_state == "expired"]

    # Case 2: Only expired entries exist -> skip LLM
    if not usable and expired_only:
        facts = [_build_fact_for_candidate(c) for c in expired_only]
        limitations = _unique_preserve(
            [note for c in expired_only for note in c.unverified_notes_by_source_id.values()]
        )
        expired_boundaries = ["仅有失效历史条目时，不得输出肯定装运建议；需经官方渠道核实最新有效规定。"]
        _append_realtime_boundary(expired_boundaries, extraction)
        return DecisionAssistantData(
            mode=extraction.mode,
            status="insufficient_evidence",
            degraded_reason=None,
            headline_recommendation=(
                f"当前仅检索到 {country_disp} 的已失效（expired）历史条目，不能作为当前装运或清关执行依据；"
                "请向官方机构或授权检验代理核实最新有效法规后再做装船决定。"
            ),
            known_conditions=extraction.known_conditions,
            applicability_scope=ApplicabilityScope(
                summary=f"仅命中 {country_disp} 的已失效（expired）历史条目，不可作为当前合规依据。",
                countries=[CountryOut(code=country_code, name=country_name)],
                transit_notes=transit_notes,
                review_warnings=["检索到的条目均已失效（expired），仅作历史背景说明，不可作为当前装运或清关依据。"],
                source_limitations=limitations,
                boundaries=expired_boundaries,
            ),
            facts=facts,
            open_questions=_build_open_questions(extraction, has_unrecorded_country=True),
            checklist=[
                ChecklistItem(
                    order=1,
                    action=f"核对 {country_disp} 失效条目对应的最新官方修订公告或现行强制标准清单",
                    owner="出口合规负责人 / 进口商",
                    evidence_needed="目的国最新官方生效公告或授权机构书面确认",
                    blocks_next_step="确认原历史制度是否已更新、废止或替换为新流程",
                    requirement_type="recommended_verify",
                    country_code=country_code,
                    citations=[],
                )
            ],
            comparison_rows=[],
            meta=DecisionMeta(
                request_id=request_id,
                candidate_count=candidate_count,
                llm_used=False,
                disclaimer=_DISCLAIMER,
            ),
        )

    # Case 3: Usable entries exist. Skip LLM if llm_client is None.
    if llm_client is None:
        return _build_deterministic_single_or_checklist(
            extraction=extraction,
            usable=usable,
            expired_only=expired_only,
            request_id=request_id,
            degraded_reason="missing_api_key",
        )

    ordered_candidates = usable + expired_only
    user_payload, redacted_categories = build_user_payload(
        extraction=extraction,
        raw_question=raw_question,
        raw_conditions=raw_conditions,
        candidates=ordered_candidates,
    )
    redaction_boundaries = (
        [f"隐私与商秘保护：送往模型前已自动脱敏以下敏感信息类别：{'、'.join(redacted_categories)}。"]
        if redacted_categories
        else []
    )
    system_prompt = build_system_prompt(extraction.mode)

    try:
        raw_output = llm_client.generate(system_prompt=system_prompt, user_payload=user_payload)
    except (DecisionLLMTimeoutError, TimeoutError):
        return _build_deterministic_single_or_checklist(
            extraction=extraction,
            usable=usable,
            expired_only=expired_only,
            request_id=request_id,
            degraded_reason="llm_timeout",
            extra_boundaries=redaction_boundaries,
        )
    except (DecisionLLMUpstreamError, DecisionLLMError):
        return _build_deterministic_single_or_checklist(
            extraction=extraction,
            usable=usable,
            expired_only=expired_only,
            request_id=request_id,
            degraded_reason="llm_upstream_error",
            extra_boundaries=redaction_boundaries,
        )

    try:
        parsed = _parse_llm_output(
            raw_output,
            mode=extraction.mode,
            target_countries=[country_code],
        )
    except _InvalidModelOutputError:
        return _build_deterministic_single_or_checklist(
            extraction=extraction,
            usable=usable,
            expired_only=expired_only,
            request_id=request_id,
            degraded_reason="invalid_model_output",
            extra_boundaries=redaction_boundaries,
        )

    try:
        return _validate_and_backfill_single_or_checklist(
            parsed=parsed,
            extraction=extraction,
            usable=usable,
            all_candidates=ordered_candidates,
            request_id=request_id,
            redaction_boundaries=redaction_boundaries,
        )
    except _CitationValidationError:
        return _build_deterministic_single_or_checklist(
            extraction=extraction,
            usable=usable,
            expired_only=expired_only,
            request_id=request_id,
            degraded_reason="citation_validation_failed",
            extra_boundaries=redaction_boundaries,
        )


def _cell_status_for_candidates(candidates: list[VerifiedCandidate]) -> ComparisonCellStatus:
    usable = [c for c in candidates if c.review_state in ("current", "due")]
    if not usable:
        return "insufficient_data"
    if any(c.review_state == "due" for c in usable):
        return "due_review"
    if any(c.unverified_notes_by_source_id for c in usable):
        return "unverified_source"
    return "supported"


def _build_compare_cell(
    dimension: str,
    country_code: str,
    country_name: str,
    candidates: list[VerifiedCandidate],
) -> ComparisonCell:
    usable = [c for c in candidates if c.review_state in ("current", "due")]
    if not usable:
        expired_only = [c for c in candidates if c.review_state == "expired"]
        summary = (
            "资料不足：仅检索到已失效（expired）历史条目，无当前有效公开条目（不借用邻国规则）。"
            if expired_only
            else "资料不足：当前知识库暂无该国当前有效公开条目（不借用邻国规则）。"
        )
        return ComparisonCell(
            country_code=country_code,
            country_name=country_name,
            summary=summary,
            status="insufficient_data",
            citations=[],
        )

    citations: list[DecisionCitation] = [
        build_citation(c, src) for c in usable for src in c.detail.sources
    ]
    base_status = _cell_status_for_candidates(candidates)

    if dimension == "适用范围":
        summary = "；".join(f"【{c.detail.title}】{c.detail.scope}" for c in usable)
    elif dimension == "装运前事项":
        step_texts = [
            f"{c.detail.title}：{' -> '.join(s.title for s in c.detail.steps)}"
            for c in usable
            if c.detail.steps
        ]
        summary = "；".join(step_texts) if step_texts else "官方来源未说明具体分步流程。"
        if not step_texts:
            base_status = "insufficient_data"
    elif dimension == "单证":
        doc_parts = [f"【{c.detail.title}】{c.detail.summary}" for c in usable]
        summary = "；".join(doc_parts)
    elif dimension == "费用/周期":
        fee_parts: list[str] = []
        has_any_data = False
        for c in usable:
            cost_val = c.detail.cost if c.detail.cost is not None else "官方来源未说明"
            dur_val = c.detail.duration if c.detail.duration is not None else "官方来源未说明"
            if c.detail.cost is not None or c.detail.duration is not None:
                has_any_data = True
            fee_parts.append(f"【{c.detail.title}】费用：{cost_val}；周期：{dur_val}")
        summary = "；".join(fee_parts)
        if not has_any_data:
            base_status = "insufficient_data"
    else:  # "待核实项"
        verify_notes: list[str] = []
        for c in usable:
            if c.review_state == "due":
                verify_notes.append(f"【{c.detail.title}】处于待复核状态（due），须核对最新官方公告。")
            for note in c.unverified_notes_by_source_id.values():
                verify_notes.append(note)
        verify_notes = _unique_preserve(verify_notes)
        if verify_notes:
            summary = "；".join(verify_notes)
        else:
            summary = "请按具体产品 HS 编码向该国官方或授权机构核对当期受管清单与费用。"

    return ComparisonCell(
        country_code=country_code,
        country_name=country_name,
        summary=summary,
        status=base_status,
        citations=citations,
    )


def _build_deterministic_compare(
    *,
    extraction: ExtractedContext,
    c1: str,
    c2: str,
    cand1: list[VerifiedCandidate],
    cand2: list[VerifiedCandidate],
    request_id: str,
    degraded_reason: DegradedReason | None = "missing_api_key",
    extra_boundaries: list[str] | None = None,
) -> DecisionAssistantData:
    all_candidates = cand1 + cand2
    usable_all = [c for c in all_candidates if c.review_state in ("current", "due")]
    n1 = extraction.country_names.get(c1, c1)
    n2 = extraction.country_names.get(c2, c2)

    rows = [
        ComparisonRow(
            dimension=dim,
            cells=[
                _build_compare_cell(dim, c1, n1, cand1),
                _build_compare_cell(dim, c2, n2, cand2),
            ],
        )
        for dim in COMPARISON_DIMENSIONS
    ]

    facts = [_build_fact_for_candidate(c) for c in all_candidates]
    status = "retrieval_only" if usable_all else "insufficient_evidence"
    final_degraded_reason = degraded_reason if status == "retrieval_only" else None
    source_limitations = _unique_preserve(
        [note for c in usable_all for note in c.unverified_notes_by_source_id.values()]
    )
    review_warnings = (
        ["对比结果包含待复核（due）条目，关键装运决策前请核对最新官方来源。"]
        if any(c.review_state == "due" for c in usable_all)
        else []
    )
    compare_boundaries: list[str] = list(extra_boundaries or [])
    if status == "retrieval_only":
        compare_boundaries.append(
            f"当前为纯检索降级模式（{_degraded_reason_label(final_degraded_reason)}），逐国展示原文检索对比结果。"
        )
    compare_boundaries.append(
        "仅作逐国客观规则列示，不进行优劣排名或打分评价；缺失费用或周期的格子标注为“官方来源未说明”或“资料不足”，不推算金额。"
    )
    _append_realtime_boundary(compare_boundaries, extraction)
    compare_boundaries = _unique_preserve(compare_boundaries)

    headline = (
        f"已分别检索 {extraction.country_display(c1)} 与 {extraction.country_display(c2)} 的公开条目（纯检索模式）："
        "下表按 5 个合规维度逐国列示原文依据与资料缺口，不因条目数量少而推断准入门槛或办理成本存在优劣差异。"
        if status == "retrieval_only"
        else f"当前知识库缺乏 {extraction.country_display(c1)} 与 {extraction.country_display(c2)} 的当前有效公开对比条目，"
        "无法生成有效对比结论；请直接向两国官方监管机构或授权检验机构核实最新规定。"
    )

    return DecisionAssistantData(
        mode="compare",
        status=status,
        degraded_reason=final_degraded_reason,
        headline_recommendation=headline,
        known_conditions=extraction.known_conditions,
        applicability_scope=ApplicabilityScope(
            summary=f"逐国检索对比 {extraction.country_display(c1)} 与 {extraction.country_display(c2)}。",
            countries=[CountryOut(code=c1, name=n1), CountryOut(code=c2, name=n2)],
            transit_notes=_build_transit_notes(extraction),
            review_warnings=review_warnings,
            source_limitations=source_limitations,
            boundaries=compare_boundaries,
        ),
        facts=facts,
        open_questions=_build_open_questions(extraction),
        checklist=[],
        comparison_rows=rows,
        meta=DecisionMeta(
            request_id=request_id,
            candidate_count=len(all_candidates),
            llm_used=False,
            disclaimer=_DISCLAIMER,
        ),
    )


def _run_compare_with_countries(
    *,
    session: Session,
    clock: Clock,
    settings: Settings,
    extraction: ExtractedContext,
    raw_question: str,
    raw_conditions: DecisionConditionsInput,
    llm_client: DecisionLLMClient | None,
    request_id: str,
) -> DecisionAssistantData:
    if len(extraction.compare_countries) < 2:
        clarify_boundaries = ["双国比较仅对比明确指定的两国公开条目，仅作客观规则列示，不进行优劣排名或打分评价。"]
        _append_realtime_boundary(clarify_boundaries, extraction)
        return DecisionAssistantData(
            mode="compare",
            status="needs_clarification",
            degraded_reason=None,
            headline_recommendation="请提供两个不同的非洲目的国（如肯尼亚 KE 与尼日利亚 NG），以便逐项对比。",
            known_conditions=extraction.known_conditions,
            applicability_scope=ApplicabilityScope(
                summary="双国比较模式需要明确两个不同的最终进口国家。",
                countries=[],
                transit_notes=_build_transit_notes(extraction),
                review_warnings=[],
                source_limitations=[],
                boundaries=clarify_boundaries,
            ),
            facts=[],
            open_questions=[
                OpenQuestion(
                    key="compare_countries",
                    question="请明确需要对比的两个目的国（例如：肯尼亚 KE 与尼日利亚 NG）。",
                    why_it_matters="双国比较将按 5 个维度分别检索两国公开合规依据并独立标出资料缺口。",
                )
            ],
            checklist=[],
            comparison_rows=[],
            meta=DecisionMeta(
                request_id=request_id,
                candidate_count=0,
                llm_used=False,
                disclaimer=_DISCLAIMER,
            ),
        )

    c1, c2 = extraction.compare_countries[:2]
    cand1 = retrieve_for_country(session, clock, c1, extraction, settings.decision_max_candidates)
    cand2 = retrieve_for_country(session, clock, c2, extraction, settings.decision_max_candidates)
    all_candidates = cand1 + cand2
    usable_all = [c for c in all_candidates if c.review_state in ("current", "due")]

    # If neither country has usable entries (empty/draft-only/expired-only), skip LLM -> insufficient_evidence
    if not usable_all:
        return _build_deterministic_compare(
            extraction=extraction,
            c1=c1,
            c2=c2,
            cand1=cand1,
            cand2=cand2,
            request_id=request_id,
            degraded_reason=None,
        )

    if llm_client is None:
        return _build_deterministic_compare(
            extraction=extraction,
            c1=c1,
            c2=c2,
            cand1=cand1,
            cand2=cand2,
            request_id=request_id,
            degraded_reason="missing_api_key",
        )

    user_payload, redacted_categories = build_user_payload(
        extraction=extraction,
        raw_question=raw_question,
        raw_conditions=raw_conditions,
        candidates=all_candidates,
    )
    redaction_boundaries = (
        [f"隐私与商秘保护：送往模型前已自动脱敏以下敏感信息类别：{'、'.join(redacted_categories)}。"]
        if redacted_categories
        else []
    )
    system_prompt = build_system_prompt("compare")

    try:
        raw_output = llm_client.generate(system_prompt=system_prompt, user_payload=user_payload)
    except (DecisionLLMTimeoutError, TimeoutError):
        return _build_deterministic_compare(
            extraction=extraction,
            c1=c1,
            c2=c2,
            cand1=cand1,
            cand2=cand2,
            request_id=request_id,
            degraded_reason="llm_timeout",
            extra_boundaries=redaction_boundaries,
        )
    except (DecisionLLMUpstreamError, DecisionLLMError):
        return _build_deterministic_compare(
            extraction=extraction,
            c1=c1,
            c2=c2,
            cand1=cand1,
            cand2=cand2,
            request_id=request_id,
            degraded_reason="llm_upstream_error",
            extra_boundaries=redaction_boundaries,
        )

    try:
        parsed = _parse_llm_output(
            raw_output,
            mode="compare",
            target_countries=[c1, c2],
        )
    except _InvalidModelOutputError:
        return _build_deterministic_compare(
            extraction=extraction,
            c1=c1,
            c2=c2,
            cand1=cand1,
            cand2=cand2,
            request_id=request_id,
            degraded_reason="invalid_model_output",
            extra_boundaries=redaction_boundaries,
        )

    try:
        return _validate_and_backfill_compare(
            parsed=parsed,
            extraction=extraction,
            c1=c1,
            c2=c2,
            cand1=cand1,
            cand2=cand2,
            request_id=request_id,
            redaction_boundaries=redaction_boundaries,
        )
    except _CitationValidationError:
        return _build_deterministic_compare(
            extraction=extraction,
            c1=c1,
            c2=c2,
            cand1=cand1,
            cand2=cand2,
            request_id=request_id,
            degraded_reason="citation_validation_failed",
            extra_boundaries=redaction_boundaries,
        )


def run_decision_assistant(
    *,
    session: Session,
    clock: Clock,
    settings: Settings,
    payload: DecisionAssistantRequest,
    llm_client: DecisionLLMClient | None,
    request_id: str,
) -> DecisionAssistantData:
    """Execute bounded 5-stage decision pipeline for single, compare, and checklist modes."""
    extraction = extract_context(session, payload.question, payload.conditions, mode=payload.mode)

    if extraction.out_of_scope_realtime:
        return _run_realtime_boundary(extraction, request_id)

    if payload.mode == "compare":
        return _run_compare_with_countries(
            session=session,
            clock=clock,
            settings=settings,
            extraction=extraction,
            raw_question=payload.question,
            raw_conditions=payload.conditions,
            llm_client=llm_client,
            request_id=request_id,
        )

    if extraction.destination_country is None:
        return _run_needs_clarification_single(extraction, request_id)

    return _run_single_or_checklist_with_country(
        session=session,
        clock=clock,
        settings=settings,
        extraction=extraction,
        raw_question=payload.question,
        raw_conditions=payload.conditions,
        llm_client=llm_client,
        request_id=request_id,
    )
