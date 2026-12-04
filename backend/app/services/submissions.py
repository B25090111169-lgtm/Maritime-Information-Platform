"""Submission intake: validation, HTTPS-only links, in-process rate limiting.

Nothing here publishes content. A submission is stored for manual handling and
never shows up in public lists, search, home page or stats.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime, timezone
from urllib.parse import urlparse
from uuid import uuid4

from sqlalchemy.orm import Session

from ..models import Submission
from ..repositories import content as repo

DESCRIPTION_MAX = 4000
SUGGESTION_MAX = 4000
CONTACT_MAX = 200
SOURCE_URL_MAX = 2048


class SubmissionInvalid(Exception):
    def __init__(self, fields: dict[str, str]) -> None:
        self.fields = fields
        super().__init__("invalid submission")


class RateLimiter:
    """Fixed-window per-client limiter. Single process only, by design."""

    def __init__(self, limit: int, window_seconds: int) -> None:
        self._limit = limit
        self._window = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str, now: float | None = None) -> bool:
        moment = time.monotonic() if now is None else now
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and moment - bucket[0] >= self._window:
                bucket.popleft()
            if len(bucket) >= self._limit:
                return False
            bucket.append(moment)
            if len(self._hits) > 5000:
                for stale in [k for k, v in self._hits.items() if not v]:
                    self._hits.pop(stale, None)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def _clean_string(value: object, field: str, fields: dict[str, str]) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        fields[field] = "该字段必须是字符串"
        return None
    trimmed = value.strip()
    return trimmed or None


def validate_source_url(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise SubmissionInvalid({"source_url": "来源链接必须是字符串"})
    text = value.strip() or None
    if text is None:
        return None
    if len(text) > SOURCE_URL_MAX:
        raise SubmissionInvalid({"source_url": "来源链接过长"})
    parsed = urlparse(text)
    if parsed.scheme != "https":
        raise SubmissionInvalid({"source_url": "来源链接必须使用 HTTPS"})
    if not parsed.hostname:
        raise SubmissionInvalid({"source_url": "来源链接缺少主机名"})
    if parsed.username or parsed.password:
        raise SubmissionInvalid({"source_url": "来源链接不得内嵌账号密码"})
    return text


def validate_payload(session: Session, payload: dict) -> dict:
    fields: dict[str, str] = {}
    kind = payload.get("type")
    if kind not in ("correction", "entry"):
        fields["type"] = "类型必须是 correction 或 entry"

    description = _clean_string(payload.get("description"), "description", fields)
    if "description" not in fields:
        if description is None:
            fields["description"] = "请填写问题或内容说明"
        elif len(description) > DESCRIPTION_MAX:
            fields["description"] = f"说明不得超过 {DESCRIPTION_MAX} 字"

    suggestion = _clean_string(payload.get("suggestion"), "suggestion", fields)
    if suggestion is not None and len(suggestion) > SUGGESTION_MAX:
        fields["suggestion"] = f"建议不得超过 {SUGGESTION_MAX} 字"

    contact = _clean_string(payload.get("contact"), "contact", fields)
    if contact is not None and len(contact) > CONTACT_MAX:
        fields["contact"] = f"联系方式不得超过 {CONTACT_MAX} 字"

    entry_slug = _clean_string(payload.get("entry_slug"), "entry_slug", fields)
    if "entry_slug" not in fields:
        if kind == "correction" and entry_slug is None:
            fields["entry_slug"] = "纠错必须关联一个已公开条目"
        if entry_slug is not None and not repo.entry_exists_public(session, entry_slug):
            fields["entry_slug"] = "关联条目不存在或未公开"

    source_url = None
    try:
        source_url = validate_source_url(payload.get("source_url"))
    except SubmissionInvalid as exc:
        fields.update(exc.fields)

    if fields:
        raise SubmissionInvalid(fields)

    return {
        "type": kind,
        "entry_slug": entry_slug,
        "description": description,
        "suggestion": suggestion,
        "source_url": source_url,
        "contact": contact,
    }


def create_submission(session: Session, payload: dict) -> dict:
    clean = validate_payload(session, payload)
    row = Submission(
        id=str(uuid4()),
        status="pending",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
        **clean,
    )
    session.add(row)
    session.flush()
    return {"id": row.id, "status": row.status, "created_at": row.created_at}
