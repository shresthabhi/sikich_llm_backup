"""Request logging middleware (method / path / status / latency / request-id).

Implemented as a pure ASGI middleware (not Starlette's BaseHTTPMiddleware) so it
passes streaming responses (SSE) straight through without buffering. The
BaseHTTPMiddleware base wraps responses in an internal generator that adds
noticeable latency on long-lived streams (encode/starlette#1012), which we
explicitly avoid here.
"""

import logging
import time
import uuid
from typing import Awaitable, Callable

logger = logging.getLogger("api.access")


Scope = dict
Message = dict
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]


class RequestLoggingMiddleware:
    """Pure ASGI logging middleware.

    Streams pass through untouched: we only intercept the ``http.response.start``
    message to capture the status code and inject the ``X-Request-ID`` header,
    then forward every other message verbatim. Latency is measured from
    request entry to the final ``http.response.body`` with ``more_body=False``.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = self._extract_or_make_request_id(scope)
        # Stash on scope.state so handlers can read it if they need to
        scope.setdefault("state", {})
        scope["state"]["request_id"] = request_id

        start = time.perf_counter()
        status_holder = {"status": 0}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message.get("status", 0)
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.info(
                "%s %s %s %.1fms req_id=%s",
                scope.get("method", "-"),
                scope.get("path", "-"),
                status_holder["status"] or 0,
                elapsed_ms,
                request_id,
            )

    @staticmethod
    def _extract_or_make_request_id(scope: Scope) -> str:
        for name, value in scope.get("headers", []):
            if name == b"x-request-id":
                try:
                    return value.decode("ascii")
                except UnicodeDecodeError:
                    break
        return uuid.uuid4().hex
