"""Refuses requests that another website makes through the user's browser.

The API has no login of its own, so any page open in a browser that can reach PennySpy could
otherwise call it. Browsers send `Origin` on every cross-site call a script makes and on form
posts, and a page cannot forge it. PennySpy's web UI is served by the API itself, so its origin
always matches the address the request was sent to. Clients that aren't browsers (curl, scripts)
send no `Origin` and are not affected.
"""

from __future__ import annotations

from logging import getLogger
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

logger = getLogger(__name__)

DEFAULT_PORTS = {"http": 80, "https": 443}


class OriginGuard:
    """ASGI middleware answering 403 when `Origin` is not the address PennySpy was reached at."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or _is_same_origin(Headers(scope=scope)):
            await self.app(scope, receive, send)
            return
        logger.warning("Refused a cross-site %s %s", scope.get("method", "?"), scope.get("path", "?"))
        response = JSONResponse({"detail": "Requests from other websites are not allowed."}, status_code=403)
        await response(scope, receive, send)


def _is_same_origin(headers: Headers) -> bool:
    origin = headers.get("origin")
    if origin is None:
        return True
    # A reverse proxy may rewrite Host and pass the original on. A page cannot add this header to a
    # cross-site call: the browser asks first with OPTIONS, which is refused here too.
    host = headers.get("x-forwarded-host") or headers.get("host", "")
    try:
        parts = urlsplit(origin)
        default_port = DEFAULT_PORTS.get(parts.scheme)
        target = urlsplit(f"//{host}")
        return (
            default_port is not None
            and parts.hostname is not None
            and parts.hostname == target.hostname
            and (parts.port or default_port) == (target.port or default_port)
        )
    except ValueError:
        return False
