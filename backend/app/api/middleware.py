"""Request body size guard and baseline HTTP security/cache headers.

Rejects oversized payloads before the route reads them, both via the declared
``Content-Length`` and by counting streamed chunks.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .errors import error_response


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return

        headers = {key.decode("latin-1").lower(): value for key, value in scope.get("headers", [])}
        declared = headers.get("content-length")
        if declared is not None:
            try:
                if int(declared) > self.max_bytes:
                    await self._too_large(scope, send)
                    return
            except ValueError:
                pass

        chunks: list[bytes] = []
        received = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                break
            chunk = message.get("body", b"")
            received += len(chunk)
            if received > self.max_bytes:
                await self._too_large(scope, send)
                return
            if chunk:
                chunks.append(chunk)
            if not message.get("more_body", False):
                break

        body = b"".join(chunks)
        sent = False

        async def replay_receive() -> Message:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)

    async def _too_large(self, scope: Scope, send: Send) -> None:
        response = error_response(
            413, "PAYLOAD_TOO_LARGE", "请求体过大，请精简内容后重试"
        )
        await response(scope, _empty_receive, send)


class SecurityHeadersMiddleware:
    """Attach baseline security headers and explicit Cache-Control to HTTP responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET")
        path = scope.get("path", "")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw_headers = list(message.get("headers", []))
                existing = {key.decode("latin-1").lower() for key, _ in raw_headers}

                defaults: list[tuple[bytes, bytes]] = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"x-frame-options", b"DENY"),
                ]
                if method not in ("GET", "HEAD") or path == "/api/v1/health":
                    defaults.append((b"cache-control", b"no-store"))
                elif path.startswith("/api/"):
                    defaults.append((b"cache-control", b"no-cache"))

                for name, value in defaults:
                    if name.decode("latin-1") not in existing:
                        raw_headers.append((name, value))

                message = {**message, "headers": raw_headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


async def _empty_receive() -> Message:
    return {"type": "http.request", "body": b"", "more_body": False}
