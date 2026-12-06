"""LLM client protocol and stdlib-only OpenAI-compatible HTTP implementation."""

from __future__ import annotations

import http.client
import json
import math
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

_ORIG_URLOPEN = urllib.request.urlopen
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class DecisionLLMError(Exception):
    """Base error raised by DecisionLLMClient implementations."""


class DecisionLLMTimeoutError(DecisionLLMError):
    """Raised when the upstream LLM request times out."""


class DecisionLLMUpstreamError(DecisionLLMError):
    """Raised when the upstream LLM endpoint fails or returns an invalid envelope."""


class DecisionLLMClient(Protocol):
    """OpenAI-compatible JSON generation boundary (injected via FastAPI deps)."""

    def generate(self, *, system_prompt: str, user_payload: dict[str, Any]) -> str: ...


def _is_timeout_exception(exc: object) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    if isinstance(exc, BaseException):
        return "timed out" in str(exc).lower()
    if isinstance(exc, str):
        return "timed out" in exc.lower()
    return False


@dataclass(frozen=True)
class HttpDecisionLLMClient:
    """OpenAI-compatible Chat Completions client using Python stdlib ``urllib.request`` only."""

    base_url: str
    api_key: str
    model: str
    timeout_seconds: float = 15.0
    temperature: float = 0.1

    def generate(self, *, system_prompt: str, user_payload: dict[str, Any]) -> str:
        parsed = urllib.parse.urlsplit(self.base_url.strip())
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            raise DecisionLLMUpstreamError("Invalid LLM base URL scheme or host")

        if not self.api_key.strip():
            raise DecisionLLMUpstreamError("Missing LLM API key")

        timeout = (
            float(self.timeout_seconds)
            if math.isfinite(self.timeout_seconds) and self.timeout_seconds > 0
            else 15.0
        )
        endpoint = f"{self.base_url.strip().rstrip('/')}/chat/completions"
        request_body = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": json.dumps(user_payload, ensure_ascii=False),
                    },
                ],
                "response_format": {"type": "json_object"},
                "temperature": self.temperature,
            },
            ensure_ascii=False,
        ).encode("utf-8")

        req = urllib.request.Request(
            endpoint,
            data=request_body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json; charset=utf-8",
                "Accept": "application/json",
            },
            method="POST",
        )

        is_loopback = (parsed.hostname or "").lower() in _LOOPBACK_HOSTS
        use_direct_loopback = is_loopback and urllib.request.urlopen is _ORIG_URLOPEN

        try:
            if use_direct_loopback:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                ctx_mgr = opener.open(req, timeout=timeout)
            else:
                ctx_mgr = urllib.request.urlopen(req, timeout=timeout)
            with ctx_mgr as resp:
                raw_bytes = resp.read()
        except urllib.error.HTTPError as exc:
            status_code = exc.code
            try:
                exc.close()
            except Exception:  # noqa: BLE001
                pass
            raise DecisionLLMUpstreamError(f"LLM upstream returned HTTP {status_code}") from None
        except (TimeoutError, socket.timeout):
            raise DecisionLLMTimeoutError("LLM request timed out") from None
        except urllib.error.URLError as exc:
            if _is_timeout_exception(exc.reason) or _is_timeout_exception(exc):
                raise DecisionLLMTimeoutError("LLM request timed out") from None
            reason_name = type(exc.reason).__name__ if exc.reason is not None else "URLError"
            raise DecisionLLMUpstreamError(f"LLM upstream connection failed ({reason_name})") from None
        except (OSError, http.client.HTTPException) as exc:
            if _is_timeout_exception(exc):
                raise DecisionLLMTimeoutError("LLM request timed out") from None
            raise DecisionLLMUpstreamError(f"LLM upstream transport error ({type(exc).__name__})") from None

        try:
            raw_text = raw_bytes.decode("utf-8")
            envelope = json.loads(raw_text)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise DecisionLLMUpstreamError("LLM upstream returned invalid JSON envelope") from None

        if not isinstance(envelope, dict):
            raise DecisionLLMUpstreamError("LLM upstream response envelope must be a JSON object")
        choices = envelope.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise DecisionLLMUpstreamError("LLM upstream response missing choices[0]")
        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise DecisionLLMUpstreamError("LLM upstream response missing choices[0].message")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise DecisionLLMUpstreamError("LLM upstream response missing non-empty message.content")
        return content
