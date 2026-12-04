"""Full-text search without an external index.

Normalised text + parameter-bound ``LIKE`` (``autoescape=True``), so ``%`` and
``_`` stay literal. Ranking is stable: token hits in title, then summary, then
``last_verified DESC`` and ``slug ASC``.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..core.clock import Clock
from ..models import Entry
from ..repositories import content as repo
from ..schemas.dto import ExcerptSegment, SearchHit
from .content import entry_card, resolve_category
from .normalize import (
    QueryError,
    markdown_to_text,
    normalize,
    tokenize_query,
)


@dataclass
class ScoredEntry:
    entry: Entry
    title_hits: int
    summary_hits: int


def _primary_field_texts(entry: Entry) -> tuple[str, str, str]:
    """title, summary, remaining visible text - all normalised."""
    return (
        normalize(entry.title),
        normalize(entry.summary),
        normalize(
            " ".join(
                [
                    markdown_to_text(entry.body_md),
                    entry.scope,
                    " ".join(f"{step.title} {step.detail}" for step in entry.steps),
                    " ".join(source.quote for source in entry.sources),
                ]
            )
        ),
    )


def score_and_rank(entries: list[Entry], tokens: list[str]) -> list[ScoredEntry]:
    """Every token must hit some field; ties break on title/summary then date."""
    scored: list[ScoredEntry] = []
    for entry in entries:
        title, summary, rest = _primary_field_texts(entry)
        title_hits = summary_hits = 0
        ok = True
        for token in tokens:
            if token in title:
                title_hits += 1
            elif token in summary:
                summary_hits += 1
            elif token not in rest:
                ok = False
                break
        if ok:
            scored.append(ScoredEntry(entry, title_hits, summary_hits))
    scored.sort(
        key=lambda item: (
            -item.title_hits,
            -item.summary_hits,
            -item.entry.last_verified.toordinal(),
            item.entry.slug,
        )
    )
    return scored


def _excerpt(entry: Entry, tokens: list[str], max_len: int = 120) -> list[ExcerptSegment]:
    """Build segments from the ORIGINAL text, never from normalised offsets.

    The first token that appears in a readable field wins; the snippet is cut
    from the raw string by locating the raw token spelling case-insensitively
    via ``casefold`` walking, so escaping artefacts never reach the browser.
    """
    candidates: list[tuple[str, str]] = [
        ("summary", entry.summary),
        ("body", markdown_to_text(entry.body_md)),
        ("steps", " ".join(f"{step.title}：{step.detail}" for step in entry.steps)),
        ("sources", " ".join(source.quote for source in entry.sources)),
    ]
    for token in tokens:
        for _field, text in candidates:
            span = _find_token_span(text, token)
            if span is None:
                continue
            start, end = span
            left = max(0, start - 40)
            right = min(len(text), end + 80)
            prefix = "…" if left > 0 else ""
            suffix = "…" if right < len(text) else ""
            before = text[left:start]
            middle = text[start:end]
            after = text[end:right]
            segments = [
                ExcerptSegment(text=f"{prefix}{before}", matched=False),
                ExcerptSegment(text=middle, matched=True),
                ExcerptSegment(text=f"{after}{suffix}", matched=False),
            ]
            return [segment for segment in segments if segment.text]
    summary = entry.summary
    trimmed = summary[:max_len] + ("…" if len(summary) > max_len else "")
    return [ExcerptSegment(text=trimmed, matched=False)] if trimmed else []


def _find_token_span(text: str, token: str) -> tuple[int, int] | None:
    """Locate a normalised token inside raw text.

    NFKC/casefold do not preserve 1:1 offsets, so we compare a width-preserving
    fold first and fall back to a plain case-insensitive scan.
    """
    if not token:
        return None
    folded = text.casefold()
    index = folded.find(token)
    if index != -1 and _width_stable(text, token):
        return index, index + len(token)
    lowered = text.lower()
    index = lowered.find(token)
    if index != -1:
        return index, index + len(token)
    # Last resort: normalise character by character to map offsets back.
    normalised_chars: list[str] = []
    offsets: list[int] = []
    for position, char in enumerate(text):
        normalised = normalize(char)
        if not normalised:
            continue
        normalised_chars.append(normalised)
        offsets.extend([position] * len(normalised))
    joined = "".join(normalised_chars)
    index = joined.find(token)
    if index == -1:
        return None
    start = offsets[index]
    end_char_index = index + len(token) - 1
    end = offsets[end_char_index] + 1
    return start, end


def _width_stable(text: str, token: str) -> bool:
    return normalize(text) == text.casefold()


def search(
    session: Session,
    clock: Clock,
    *,
    q: str,
    category: str | None,
    countries: list[str],
    industries: list[str],
    audiences: list[str],
    cost: str | None,
    updated: str | None,
    page: int,
    page_size: int,
) -> dict:
    today = clock.today()
    try:
        tokens = tokenize_query(q)
    except QueryError as exc:
        raise QueryError(str(exc)) from exc

    category_id = None
    if category is not None:
        category_id = resolve_category(session, category).id

    facet_countries, facet_industries, facet_audiences = repo.facet_values(
        session, category_id=category_id
    )
    base = {
        "items": [],
        "total": 0,
        "page": page,
        "page_size": page_size,
        "facets": {
            "countries": facet_countries,
            "industries": facet_industries,
            "audiences": facet_audiences,
        },
        "q": (q or "").strip(),
    }
    if not tokens:
        return base

    updated_days = None if updated in (None, "all") else int(updated)
    candidates = repo.search_candidates(
        session,
        tokens,
        category_id=category_id,
        countries=countries,
        industries=industries,
        audiences=audiences,
        cost_kind=cost,
        updated_days=updated_days,
        today=today,
    )
    scored = score_and_rank(candidates, tokens)

    total = len(scored)
    start = (page - 1) * page_size
    window = scored[start : start + page_size]
    hits = [
        SearchHit(entry=entry_card(item.entry, today), excerpt=_excerpt(item.entry, tokens))
        for item in window
    ]
    return {**base, "items": hits, "total": total}
