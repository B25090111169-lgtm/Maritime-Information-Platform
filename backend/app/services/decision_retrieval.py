"""Stage 2 & Stage 3: Country-scoped retrieval, temporal filter, and per-source caveat parsing."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..core.clock import Clock
from ..models import Entry
from ..repositories import content as repo
from ..schemas.decision_assistant import DecisionCitation, PublicReviewState
from ..schemas.dto import EntryDetail, SourceRecord
from . import content as content_service
from .decision_extraction import ExtractedContext
from .normalize import normalize, tokenize_query

_CAVEAT_SECTION_RE = re.compile(
    r"(?:^|\n)##\s*来源核验限制[^\n]*\n(.*?)(?=\n##\s|\Z)",
    re.S,
)
_QUOTED_TITLE_RE = re.compile(r"《([^》]+)》")
_MARKDOWN_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")

_NEGATIVE_MARKERS: tuple[str, ...] = (
    "未能直接复核",
    "未声称完成",
    "未能直接下载复核",
    "未能直接核验",
    "未直接验证",
    "无法直接核验",
    "未完成直接核验",
    "未直接核验",
    "azure 404",
    "返回 404",
    "http 403",
    "下载前超时",
    "冒充逐字替代",
)
_NEGATED_VERIFICATION_RE = re.compile(r"(?:不代表|不等同于).*?(?:直接验证|直接复核)")
_TRIGGER_PARA_MARKERS: tuple[str, ...] = (
    "未能直接复核",
    "未声称完成",
    "未能直接下载复核",
    "未能直接核验",
    "未直接验证",
    "无法直接核验",
    "未完成直接核验",
    "未直接核验",
)

_PUBLISHER_ACRONYMS: dict[str, tuple[str, ...]] = {
    "kenya bureau of standards": ("kebs",),
    "tanzania bureau of standards": ("tbs",),
    "uganda national bureau of standards": ("unbs",),
    "standards organisation of nigeria": ("son",),
    "ghana standards authority": ("gsa",),
    "kenya revenue authority": ("kra",),
    "nigeria customs service": ("ncs",),
}


@dataclass
class VerifiedCandidate:
    country_code: str
    detail: EntryDetail
    unverified_notes_by_source_id: dict[int, str] = field(default_factory=dict)

    @property
    def review_state(self) -> PublicReviewState:
        state = self.detail.review_state
        if state not in ("current", "due", "expired"):
            raise ValueError(f"非公开条目状态不允许进入候选: {state}")
        return state  # type: ignore[return-value]


_CONTRAST_SPLIT_RE = re.compile(r"[，,]\s*(?=(?:但|不过|而(?!且)))")
_POSITIVE_VERIFY_PHRASES: tuple[str, ...] = (
    "不因此视为未核验",
    "已完成直接核验",
    "已官网核验",
)


def _clean_markdown(text: str) -> str:
    cleaned = _MARKDOWN_BOLD_RE.sub(r"\1", text).strip()
    cleaned = re.sub(r"^核验提示[：:]\s*", "", cleaned)
    return " ".join(cleaned.split())


def _is_negative_sentence(sentence: str) -> bool:
    cf = sentence.casefold()
    if "不因此视为未核验" in cf and not any(m in cf for m in _NEGATIVE_MARKERS):
        return False
    if any(m in cf for m in _NEGATIVE_MARKERS):
        return True
    return bool(_NEGATED_VERIFICATION_RE.search(cf))


def _split_contrast_subclauses(sub: str) -> list[str]:
    """Split contrast clauses like '《Doc One》未能直接复核，但《Doc Two》不因此视为未核验'
    while preserving single-subject concession clauses like '虽返回 HTTP 200，但多次在完整下载前超时'."""
    contrast_parts = [p.strip() for p in _CONTRAST_SPLIT_RE.split(sub) if p.strip()]
    if len(contrast_parts) > 1 and (
        _is_negative_sentence(contrast_parts[0])
        or (_QUOTED_TITLE_RE.search(contrast_parts[1]) and _is_negative_sentence(contrast_parts[1]))
    ):
        expanded: list[str] = []
        for part in contrast_parts:
            expanded.extend(_split_contrast_subclauses(part))
        return expanded

    comma_parts = [p.strip() for p in re.split(r"[，,]", sub) if p.strip()]
    if len(comma_parts) > 1 and any(
        any(phrase in part for phrase in _POSITIVE_VERIFY_PHRASES) for part in comma_parts
    ):
        return comma_parts

    return [sub]


def _quoted_title_matches(qt_cf: str, title_cf: str) -> bool:
    if qt_cf == title_cf:
        return True
    if len(qt_cf) < 8 or len(title_cf) < 8:
        return False
    if title_cf.startswith(qt_cf):
        return len(title_cf) == len(qt_cf) or not title_cf[len(qt_cf)].isalnum()
    if qt_cf.startswith(title_cf):
        return len(qt_cf) == len(title_cf) or not qt_cf[len(title_cf)].isalnum()
    return False


def _unquoted_title_matches(unquoted_cf: str, title_cf: str) -> bool:
    if len(title_cf) < 8:
        return False
    pattern = re.escape(title_cf)
    if title_cf[0].isalnum() and title_cf[0].isascii():
        pattern = r"(?<![a-z0-9])" + pattern
    if title_cf[-1].isalnum() and title_cf[-1].isascii():
        pattern = pattern + r"(?![a-z0-9])"
    return re.search(pattern, unquoted_cf) is not None


def _publisher_tokens(publisher: str) -> list[str]:
    cf = publisher.casefold().strip()
    tokens: list[str] = [cf] if cf else []
    for full_name, acronyms in _PUBLISHER_ACRONYMS.items():
        if full_name in cf:
            tokens.extend(acronyms)
    for acronym in re.findall(r"\b[A-Z]{2,8}\b", publisher):
        ac_cf = acronym.casefold()
        if ac_cf not in tokens:
            tokens.append(ac_cf)
    return tokens


def parse_unverified_sources(detail: EntryDetail) -> dict[int, str]:
    """Identify ONLY the specific SourceRecords flagged as unverified in ``detail.body_md``."""
    body = detail.body_md or ""
    blocks: list[str] = []
    for m in _CAVEAT_SECTION_RE.finditer(body):
        block = m.group(1).strip()
        if block and block not in blocks:
            blocks.append(block)
    for para in re.split(r"\n\s*\n", body):
        if any(marker in para for marker in _TRIGGER_PARA_MARKERS):
            cleaned_para = para.strip()
            if cleaned_para and not any(cleaned_para in existing for existing in blocks):
                blocks.append(cleaned_para)

    if not blocks:
        return {}

    # Split into full sentences (。) and subclauses (；\n) while preserving full-sentence grouping
    clause_records: list[tuple[int, str]] = []
    sent_group_id = 0
    for block in blocks:
        plain_block = _clean_markdown(block)
        for full_sent in re.split(r"[。\n]+", plain_block):
            full_sent = full_sent.strip()
            if not full_sent:
                continue
            for sub in full_sent.split("；"):
                sub_clean = sub.strip()
                if not sub_clean:
                    continue
                for piece in _split_contrast_subclauses(sub_clean):
                    if piece and _is_negative_sentence(piece):
                        clause_records.append((sent_group_id, piece))
            sent_group_id += 1

    if not clause_records:
        return {}

    negative_sentences = [sub for _, sub in clause_records]
    sentence_titles: list[list[str]] = [
        _QUOTED_TITLE_RE.findall(sent) for sent in negative_sentences
    ]
    title_scoped_publishers: set[str] = set()
    for sent, titles in zip(negative_sentences, sentence_titles):
        if not titles:
            continue
        sent_cf = sent.casefold()
        for source in detail.sources:
            for tok in _publisher_tokens(source.publisher):
                if tok and tok in sent_cf:
                    title_scoped_publishers.add(source.publisher.casefold())

    notes: dict[int, str] = {}
    for source in detail.sources:
        title_cf = source.title.casefold().strip()
        pub_cf = source.publisher.casefold().strip()
        pub_tokens = _publisher_tokens(source.publisher)
        matched_indices: set[int] = set()
        matched_groups: set[int] = set()

        for idx, ((group_id, sent), titles) in enumerate(zip(clause_records, sentence_titles)):
            sent_cf = sent.casefold()
            matched = False

            # 1. Exact or prefix-aligned quoted-title match inside this negative clause
            for qt in titles:
                qt_cf = qt.casefold().strip()
                if _quoted_title_matches(qt_cf, title_cf):
                    matched = True
                    break

            # 2. Unquoted full title match outside 《...》 spans inside negative clause
            if not matched:
                unquoted_cf = _QUOTED_TITLE_RE.sub(" ", sent).casefold()
                if _unquoted_title_matches(unquoted_cf, title_cf):
                    matched = True

            # 3. Tanzania HS list PDF phrasing ("HS 清单" / "HS清单")
            if not matched and ("hs 清单" in sent_cf or "hs清单" in sent_cf):
                if "hs" in title_cf and any(k in title_cf for k in ("list", "codes", "清单")):
                    matched = True

            # 4. Publisher fallback ONLY when this clause is not title-scoped AND
            #    this publisher wasn't already scoped to a specific title elsewhere.
            if not matched and not titles and pub_cf not in title_scoped_publishers:
                if any(tok and tok in sent_cf for tok in pub_tokens):
                    matched = True

            if matched:
                matched_indices.add(idx)
                matched_groups.add(group_id)

        # Include sibling negative clauses in the same full sentence (。) that reference the same publisher.
        if matched_groups:
            for idx, ((group_id, sent), titles) in enumerate(zip(clause_records, sentence_titles)):
                if idx in matched_indices or group_id not in matched_groups or titles:
                    continue
                sent_cf = sent.casefold()
                if any(tok and tok in sent_cf for tok in pub_tokens):
                    matched_indices.add(idx)

        if matched_indices:
            ordered_sents: list[str] = []
            for idx in sorted(matched_indices):
                s = clause_records[idx][1]
                if s not in ordered_sents:
                    ordered_sents.append(s)
            notes[source.id] = "；".join(ordered_sents)

    return notes


def build_citation(candidate: VerifiedCandidate, source: SourceRecord) -> DecisionCitation:
    """Backfill citation strictly from DB-backed EntryDetail + SourceRecord."""
    return DecisionCitation(
        entry_slug=candidate.detail.slug,
        entry_title=candidate.detail.title,
        country_code=candidate.country_code,
        source_id=source.id,
        publisher=source.publisher,
        title=source.title,
        quote=source.quote,
        url=source.url,
        published_at=source.published_at,
        last_verified=candidate.detail.last_verified,
        effective_from=candidate.detail.effective_from,
        review_state=candidate.review_state,
        unverified_source_note=candidate.unverified_notes_by_source_id.get(source.id),
    )


def retrieve_for_country(
    session: Session,
    clock: Clock,
    country_code: str,
    extraction: ExtractedContext,
    max_candidates: int,
) -> list[VerifiedCandidate]:
    """Retrieve and verify public entries scoped strictly to ``country_code``."""
    scored: dict[str, tuple[int, Entry]] = {}

    for probe in extraction.topic_probes:
        tokens = tokenize_query(probe)
        if not tokens:
            continue
        rows = repo.search_candidates(session, tokens, countries=[country_code])
        for entry in rows:
            title_cf = normalize(entry.title)
            probe_cf = normalize(probe)
            weight = 2 if probe_cf in title_cf else 1
            prev_score, _ = scored.get(entry.slug, (0, entry))
            scored[entry.slug] = (prev_score + weight, entry)

    if not scored:
        fallback_rows = repo.search_candidates(session, [], countries=[country_code])
        for entry in fallback_rows:
            scored[entry.slug] = (0, entry)

    ordered = sorted(
        scored.values(),
        key=lambda item: (-item[0], -item[1].last_verified.toordinal(), item[1].slug),
    )[:max_candidates]

    today = clock.today()
    candidates: list[VerifiedCandidate] = []
    for _score, stub_entry in ordered:
        full_entry = repo.get_entry(session, stub_entry.slug)
        if full_entry is None or full_entry.status not in repo.PUBLIC_STATUSES:
            continue
        detail = content_service.entry_detail(session, full_entry, today)
        if detail.review_state == "draft":
            continue
        unverified = parse_unverified_sources(detail)
        candidates.append(
            VerifiedCandidate(
                country_code=country_code,
                detail=detail,
                unverified_notes_by_source_id=unverified,
            )
        )
    return candidates
