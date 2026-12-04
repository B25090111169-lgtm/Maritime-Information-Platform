"""Injectable business clock.

Every date decision in the API (review state, "last N days" windows, change
recency) goes through one clock so the browser and the server never compute
different calendar days.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Protocol
from zoneinfo import ZoneInfo

from .config import get_settings


class Clock(Protocol):
    def today(self) -> date: ...

    def now_utc(self) -> datetime: ...


class SystemClock:
    def __init__(self, timezone_name: str | None = None) -> None:
        self._tz = ZoneInfo(timezone_name or get_settings().timezone)

    def today(self) -> date:
        return datetime.now(self._tz).date()

    def now_utc(self) -> datetime:
        return datetime.now(timezone.utc)


class FixedClock:
    """Test double: a frozen calendar day plus a frozen UTC instant."""

    def __init__(self, today: date, now: datetime | None = None) -> None:
        self._today = today
        self._now = now or datetime(today.year, today.month, today.day, 12, tzinfo=timezone.utc)

    def today(self) -> date:
        return self._today

    def now_utc(self) -> datetime:
        return self._now
