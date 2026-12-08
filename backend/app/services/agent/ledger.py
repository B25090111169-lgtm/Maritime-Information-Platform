"""Evidence ledger: the only thing the agent loop accumulates across steps.

Design notes
------------
* The ledger stores ``EntryDetail``, not ``VerifiedCandidate``.
  ``VerifiedCandidate.country_code`` means "retrieved *for* this country", so
  the same entry can legitimately be retrieved for KE and UG. Storing details
  once and projecting them per target country avoids duplicate rows.
* Reference keys differ by lifetime, on purpose:
  ``(entry_slug, source_id)`` stays the in-request citation key (the existing
  contract), while ``(entry_slug, source_url)`` is the cross-turn key. Render
  rebuilds SQLite on every boot, so autoincrement ``source.id`` values are
  reassigned and must never be persisted in a client-held token.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ...core.clock import Clock
from ...repositories import content as repo
from ...schemas.dto import EntryDetail
from .. import content as content_service
from ..decision_retrieval import VerifiedCandidate, parse_unverified_sources


@dataclass
class Ledger:
    details: dict[str, EntryDetail] = field(default_factory=dict)
    unverified: dict[str, dict[int, str]] = field(default_factory=dict)
    urls: dict[tuple[str, str], int] = field(default_factory=dict)  # (slug, url) -> source_id

    def absorb(self, cands: list[VerifiedCandidate]) -> int:
        """Add unseen entries; return how many were new (idempotent per slug)."""
        added = 0
        for cand in cands:
            slug = cand.detail.slug
            if slug in self.details:
                continue
            self.details[slug] = cand.detail
            self.unverified[slug] = cand.unverified_notes_by_source_id
            for src in cand.detail.sources:
                # One URL is frequently cited by several sources (same document,
                # different quotes), so keep the first id and let citation
                # resolution go through ``EntryDetail``. Deduplicating by URL
                # also keeps the state token small.
                self.urls.setdefault((slug, src.url), src.id)
            added += 1
        return added

    def project(self, country: str) -> list[VerifiedCandidate]:
        """Project the ledger into the candidate list for one target country."""
        out: list[VerifiedCandidate] = []
        for slug, detail in self.details.items():
            if country not in detail.countries:
                continue
            out.append(
                VerifiedCandidate(
                    country_code=country,
                    detail=detail,
                    unverified_notes_by_source_id=self.unverified.get(slug, {}),
                )
            )
        out.sort(key=lambda cand: cand.detail.slug)
        return out

    def refs(self) -> list[tuple[str, str]]:
        """Stable, token-safe references: sorted ``(slug, source_url)`` pairs."""
        return sorted(self.urls)

    def hydrate(self, session: Session, clock: Clock, refs: list[tuple[str, str]]) -> int:
        """Rebuild the ledger from token references.

        An entry is skipped when it was unpublished, turned into a draft, or
        when the referenced source URL no longer exists — a stale token must
        never resurrect evidence that is no longer public.
        """
        today = clock.today()
        restored = 0
        for slug, url in refs:
            if slug in self.details:
                continue
            entry = repo.get_entry(session, slug)
            if entry is None or entry.status not in repo.PUBLIC_STATUSES:
                continue
            detail = content_service.entry_detail(session, entry, today)
            if detail.review_state == "draft":
                continue
            if url not in {src.url for src in detail.sources}:
                continue
            self.details[slug] = detail
            self.unverified[slug] = parse_unverified_sources(detail)
            for src in detail.sources:
                self.urls.setdefault((slug, src.url), src.id)
            restored += 1
        return restored
