"""Signed, stateless conversation token.

The backend keeps no session store: every turn hands the client a compressed,
HMAC-signed snapshot of the conversation. Any tampering, truncation, version
mismatch or expiry degrades silently to a fresh conversation — a broken token
must never raise and block the user.

``conditions`` holds ``DecisionConditionsInput`` (the user-supplied facts), not
``ExtractedContext``: derived fields such as ``topic_probes`` are large, change
whenever the knowledge base changes, and are recomputed every turn anyway.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
import zlib

from pydantic import BaseModel, Field

from ...schemas.decision_assistant import DecisionConditionsInput

STATE_VERSION = 1
#: Tokens older than this are treated as a new conversation.
MAX_AGE_SECONDS = 7 * 24 * 3600
#: Hard caps keep a token well below typical header/body limits.
MAX_EVIDENCE = 40
MAX_ASKED = 12
_MAX_TOKEN_CHARS = 8192


class AgentState(BaseModel):
    v: int = STATE_VERSION
    conditions: DecisionConditionsInput = Field(default_factory=DecisionConditionsInput)
    asked: list[str] = Field(default_factory=list)  # already-asked keys, prevents re-asking
    evidence: list[tuple[str, str]] = Field(default_factory=list)  # (slug, source_url)
    turns: int = 0
    iat: int = 0  # issued-at, epoch seconds

    def trimmed(self) -> AgentState:
        """Bound the token size; keep the most recent entries."""
        return self.model_copy(
            update={
                "asked": list(dict.fromkeys(self.asked))[-MAX_ASKED:],
                "evidence": list(dict.fromkeys(self.evidence))[:MAX_EVIDENCE],
            }
        )


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _signature(body: str, secret: str) -> str:
    return _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()[:16])


def save(state: AgentState, secret: str) -> str:
    payload = state.trimmed().model_copy(
        update={"v": STATE_VERSION, "iat": int(time.time())}
    )
    body = _b64(zlib.compress(payload.model_dump_json().encode(), 9))
    return f"{body}.{_signature(body, secret)}"


def load(token: str | None, secret: str, *, now: int | None = None) -> AgentState:
    """Decode a token; return an empty state for anything unusable."""
    if not token or not secret or len(token) > _MAX_TOKEN_CHARS:
        return AgentState()
    try:
        body, sig = token.rsplit(".", 1)
        if not hmac.compare_digest(sig, _signature(body, secret)):
            return AgentState()
        state = AgentState.model_validate_json(zlib.decompress(_unb64(body)))
    except Exception:  # noqa: BLE001 - a bad token is a new conversation, never an error
        return AgentState()
    if state.v != STATE_VERSION:
        return AgentState()
    current = int(time.time()) if now is None else now
    if state.iat and current - state.iat > MAX_AGE_SECONDS:
        return AgentState()
    return state.trimmed()
