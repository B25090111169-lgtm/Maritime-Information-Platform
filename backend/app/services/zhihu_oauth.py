"""Zhihu OAuth login: authorize redirect, code exchange, signed local session.

Three deliberate decisions, each driven by a platform limitation:

1. **The access token is never stored.** It is used once, at callback time, to
   read the profile, and then dropped. A login feature only needs identity, so
   keeping the token would add a leak surface that buys nothing. If a later
   feature needs user-scoped Zhihu data, it must re-authorize rather than
   resurrect a cached token.

2. **The session cookie is signed, not encrypted.** It carries only what the
   page already displays (display name, avatar URL, expiry). Nothing secret
   goes in, so an HMAC signature is the right primitive; AES would imply a
   confidentiality guarantee the contents do not need. Python's standard
   library has no AEAD, and a hand-rolled cipher here would be worse than
   honest signing.

3. **``uid`` is forced to a string.** Zhihu user ids are int64 and exceed
   JavaScript's safe integer range, so a numeric id loses precision in
   ``JSON.parse``. The conversion happens at the boundary, before the value is
   ever serialized.

CSRF: the callback does not echo ``state``, so a standard state check is not
possible. A single-use nonce cookie is set before the redirect and required on
return. That stops silent cross-site triggering, but it does not stop an
attacker who builds the whole authorization link. Describe it as partial.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

DEFAULT_AUTHORIZE_URL = "https://openapi.zhihu.com/authorize"
DEFAULT_TOKEN_URL = "https://openapi.zhihu.com/access_token"
DEFAULT_USER_URL = "https://openapi.zhihu.com/user"

NONCE_COOKIE = "zhihu_oauth_nonce"
SESSION_COOKIE = "zhihu_session"
NONCE_TTL_SECONDS = 600
#: Independent of the upstream token: how long our own session stays valid.
SESSION_TTL_SECONDS = 3600
_MAX_COOKIE_CHARS = 4096


class ZhihuOAuthError(Exception):
    """Raised when the authorization handshake cannot be completed."""


@dataclass(frozen=True)
class ZhihuProfile:
    uid: str  # string on purpose: int64 overflows JS Number
    name: str
    avatar_url: str | None
    expires_at: int

    def public_dict(self) -> dict[str, Any]:
        return {
            "uid": self.uid,
            "name": self.name,
            "avatar_url": self.avatar_url,
            "expires_at": self.expires_at,
        }


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(body: str, secret: str) -> str:
    return _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()[:16])


def new_nonce() -> str:
    return secrets.token_urlsafe(16)


def nonce_cookie_value(nonce: str, secret: str) -> str:
    body = _b64(json.dumps({"n": nonce, "iat": int(time.time())}).encode())
    return f"{body}.{_sign(body, secret)}"


def verify_nonce_cookie(raw: str | None, secret: str, *, now: int | None = None) -> bool:
    """Accept only an untampered, unexpired nonce cookie."""
    if not raw or not secret or len(raw) > _MAX_COOKIE_CHARS:
        return False
    try:
        body, signature = raw.rsplit(".", 1)
        if not hmac.compare_digest(signature, _sign(body, secret)):
            return False
        payload = json.loads(_unb64(body))
        issued = int(payload.get("iat", 0))
    except Exception:  # noqa: BLE001 - any malformed cookie simply fails the check
        return False
    current = int(time.time()) if now is None else now
    return 0 < issued <= current and current - issued <= NONCE_TTL_SECONDS


def build_authorize_url(*, authorize_url: str, app_id: str, redirect_uri: str) -> str:
    """Build the consent URL.

    ``redirect_uri`` must match the registered value exactly, including scheme,
    host, port, path and trailing slash.
    """
    if not app_id.strip() or not redirect_uri.strip():
        raise ZhihuOAuthError("app_id and redirect_uri are required")
    query = urllib.parse.urlencode(
        {"app_id": app_id, "redirect_uri": redirect_uri, "response_type": "code"}
    )
    return f"{authorize_url}?{query}"


def extract_code(params: dict[str, str]) -> str | None:
    """Read the authorization code from callback parameters.

    Observed callbacks use ``authorization_code``; ``code`` is accepted as a
    fallback so a platform change in either direction keeps working.
    """
    for key in ("authorization_code", "code"):
        value = params.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _post_form(url: str, form: dict[str, str], timeout: float) -> dict[str, Any]:
    body = urllib.parse.urlencode(form).encode()
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        status = exc.code
        try:
            exc.close()
        except Exception:  # noqa: BLE001
            pass
        raise ZhihuOAuthError(f"token endpoint returned HTTP {status}") from None
    except (TimeoutError, socket.timeout):
        raise ZhihuOAuthError("token endpoint timed out") from None
    except (urllib.error.URLError, OSError) as exc:
        raise ZhihuOAuthError(f"token endpoint unreachable ({type(exc).__name__})") from None

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ZhihuOAuthError("token endpoint returned invalid JSON") from None
    if not isinstance(payload, dict):
        raise ZhihuOAuthError("token endpoint response must be a JSON object")
    return payload


def _get_json(url: str, token: str, timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        status = exc.code
        try:
            exc.close()
        except Exception:  # noqa: BLE001
            pass
        raise ZhihuOAuthError(f"user endpoint returned HTTP {status}") from None
    except (TimeoutError, socket.timeout):
        raise ZhihuOAuthError("user endpoint timed out") from None
    except (urllib.error.URLError, OSError) as exc:
        raise ZhihuOAuthError(f"user endpoint unreachable ({type(exc).__name__})") from None

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ZhihuOAuthError("user endpoint returned invalid JSON") from None
    if not isinstance(payload, dict):
        raise ZhihuOAuthError("user endpoint response must be a JSON object")
    return payload


def exchange_code(
    *,
    token_url: str,
    app_id: str,
    app_key: str,
    redirect_uri: str,
    code: str,
    timeout_seconds: float = 10.0,
) -> str:
    """Swap the one-time authorization code for an access token."""
    payload = _post_form(
        token_url,
        {
            "app_id": app_id,
            "app_key": app_key,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
            "code": code,
        },
        timeout_seconds,
    )
    token = payload.get("access_token")
    if not isinstance(token, str) or not token.strip():
        raise ZhihuOAuthError("token response missing access_token")
    return token.strip()


def _coerce_uid(raw: object) -> str:
    """int64 ids must become strings before any JSON crosses to the browser."""
    if isinstance(raw, bool) or raw is None:
        raise ZhihuOAuthError("user response missing uid")
    if isinstance(raw, int):
        return str(raw)
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    raise ZhihuOAuthError("user response has an unusable uid")


def fetch_profile(
    *, user_url: str, access_token: str, timeout_seconds: float = 10.0
) -> ZhihuProfile:
    """Read the authorized user's public profile, then forget the token.

    ``/user`` returns a flat object, but the platform's own docs record that the
    OAuth envelope may report success as ``code: 20000`` (not 0), and that a
    missing user arrives as HTTP 200 with ``{"code": 404, "data": "User don't
    exist"}``. So neither "HTTP 200" nor "code == 0" is a reliable success test:
    the only thing that establishes a session is a parseable user identifier.
    """
    payload = _get_json(user_url, access_token, timeout_seconds)

    raw_code = payload.get("code", payload.get("Code"))
    if raw_code is not None:
        try:
            code_int = int(raw_code)
        except (TypeError, ValueError):
            raise ZhihuOAuthError("user endpoint returned a non-numeric code") from None
        # 20000 is documented success on the OAuth endpoints; 0 elsewhere.
        if code_int not in (0, 20000):
            raise ZhihuOAuthError(f"user endpoint rejected the request (code {code_int})")

    inner = payload.get("data", payload.get("Data"))
    if isinstance(inner, dict):
        body: dict[str, Any] = inner
    elif isinstance(inner, str):
        # e.g. "User don't exist": never build a session from this.
        raise ZhihuOAuthError("user endpoint returned no user object")
    else:
        body = payload

    uid = _coerce_uid(body.get("uid", body.get("id")))
    name = body.get("fullname") or body.get("name") or "知乎用户"
    avatar = body.get("avatar_path") or body.get("avatar_url")
    return ZhihuProfile(
        uid=uid,
        name=str(name)[:60],
        avatar_url=str(avatar)[:500] if isinstance(avatar, str) and avatar else None,
        expires_at=int(time.time()) + SESSION_TTL_SECONDS,
    )


def save_session(profile: ZhihuProfile, secret: str) -> str:
    body = _b64(json.dumps(profile.public_dict(), ensure_ascii=False).encode())
    return f"{body}.{_sign(body, secret)}"


def load_session(raw: str | None, secret: str, *, now: int | None = None) -> ZhihuProfile | None:
    """Decode the session cookie; expired or tampered cookies read as logged out."""
    if not raw or not secret or len(raw) > _MAX_COOKIE_CHARS:
        return None
    try:
        body, signature = raw.rsplit(".", 1)
        if not hmac.compare_digest(signature, _sign(body, secret)):
            return None
        payload = json.loads(_unb64(body))
        profile = ZhihuProfile(
            uid=_coerce_uid(payload.get("uid")),
            name=str(payload.get("name") or "知乎用户"),
            avatar_url=payload.get("avatar_url"),
            expires_at=int(payload.get("expires_at", 0)),
        )
    except Exception:  # noqa: BLE001 - an unusable cookie means "not logged in"
        return None
    current = int(time.time()) if now is None else now
    if profile.expires_at <= current:
        return None
    return profile
