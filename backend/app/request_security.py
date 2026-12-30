"""Bound request parsing and enforce a trusted production proxy boundary."""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_REQUEST_BODY_BYTES = 1024 * 1024


async def _reject(scope: Scope, receive: Receive, send: Send, status: int, detail: str) -> None:
    await JSONResponse({"detail": detail}, status_code=status,
                       headers={"Cache-Control": "no-store"})(scope, receive, send)


class BodyLimitMiddleware:
    """Buffer at most the configured byte limit before any endpoint runs.

    Content-Length is only an early rejection hint. Count real ASGI
    chunks too, including requests with no declared length. There are no
    streaming upload routes in the current API. A production reverse
    proxy must also enforce body, time and concurrency limits.
    """

    def __init__(self, app: ASGIApp, maximum: int = MAX_REQUEST_BODY_BYTES) -> None:
        self.app = app
        self.maximum = maximum

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        lengths = [value for key, value in scope.get("headers", []) if key.lower() == b"content-length"]
        declared = None
        if lengths:
            raw = lengths[0]
            if len(lengths) != 1 or not raw or not raw.isdigit():
                await _reject(scope, receive, send, 400, "Invalid request body.")
                return
            # Avoid parsing arbitrarily large numeric header strings.
            significant = raw.lstrip(b"0") or b"0"
            if len(significant) > len(str(self.maximum)) or int(significant) > self.maximum:
                await _reject(scope, receive, send, 413, "Request body is too large.")
                return
            declared = int(significant)

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                await _reject(scope, receive, send, 400, "Invalid request body.")
                return
            chunk = message.get("body", b"")
            if len(chunk) > self.maximum - len(body):
                await _reject(scope, receive, send, 413, "Request body is too large.")
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break
        if declared is not None and declared != len(body):
            await _reject(scope, receive, send, 400, "Invalid request body.")
            return

        buffered = bytes(body)
        del body
        delivered = False

        async def replay() -> Message:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": buffered, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


class ProductionBoundaryMiddleware:
    """Require the canonical public host and an HTTPS ASGI scheme.

    Trust the server's ASGI scope, NOT raw X-Forwarded-* headers. A TLS
    terminating proxy must overwrite forwarding headers and Uvicorn must
    trust only that specific proxy. Direct access to the API stays private.
    """

    def __init__(self, app: ASGIApp, authorities: frozenset[str]) -> None:
        self.app = app
        self.authorities = frozenset(authority.encode("ascii") for authority in authorities)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            if scope.get("scheme") != "https":
                await _reject(scope, receive, send, 400, "HTTPS is required in production.")
                return
            hosts = [value.lower() for key, value in scope.get("headers", []) if key.lower() == b"host"]
            if len(hosts) != 1 or hosts[0] not in self.authorities:
                await _reject(scope, receive, send, 400, "Request host rejected.")
                return
        await self.app(scope, receive, send)
