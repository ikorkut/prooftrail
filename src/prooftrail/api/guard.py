"""The outermost ASGI layer: Host and Origin checks, safe headers, and the 500 answer (K-119).

* Host: exactly one header, ``localhost`` or ``127.0.0.1`` with an optional port (DNS rebinding).
  In Docker the browser still sends the published address, so the same rule holds.
* Origin: absent (curl) is allowed. Otherwise exactly one, not ``null``, and equal to the
  request's own origin: scheme ``http``, the same host name and the same port, compared after
  lower-casing and filling in the default port 80. There is no CORS layer.
* Every response gets ``X-Content-Type-Options: nosniff``, the Content-Security-Policy of the web
  interface (K-122: only the own origin; no inline script or style; ``frame-ancestors 'none'``)
  and ``Referrer-Policy: no-referrer``. ``Cache-Control: no-store`` is added unless the response
  set its own (static CSS, JavaScript and fonts, ``web.py``).
* An unexpected exception is answered with the fixed 500 body here and **not** re-raised:
  Starlette's ServerErrorMiddleware re-raises (``starlette/middleware/errors.py``) and uvicorn
  then logs it with ``exc_info`` (``h11_impl.py``: "Exception in ASGI application"), message and
  traceback included (K-18). Only the class and the code position are logged (K-105).
"""

import logging
import re

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from prooftrail.api.errors import INTERNAL_MESSAGE, ApiCode, error_body
from prooftrail.core import error_location, get_logger, log_event

ALLOWED_HOSTS = frozenset({"localhost", "127.0.0.1"})
DEFAULT_PORT = 80
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
    "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'none'"
)
SAFE_HEADERS = (
    (b"x-content-type-options", b"nosniff"),
    (b"content-security-policy", CSP.encode()),
    (b"referrer-policy", b"no-referrer"),
)
NO_STORE = (b"cache-control", b"no-store")
_HOST = re.compile(r"([A-Za-z0-9.]+)(?::([0-9]{1,5}))?")
_ORIGIN = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*)://([A-Za-z0-9.]+)(?::([0-9]{1,5}))?")

_log = get_logger("api")


def _host_of(value: str) -> tuple[str, int] | None:
    match = _HOST.fullmatch(value)
    if match is None or match[1].lower() not in ALLOWED_HOSTS:
        return None
    port = int(match[2]) if match[2] else DEFAULT_PORT
    return (match[1].lower(), port) if 0 < port < 65536 else None


def _origin_allowed(value: str, own: tuple[str, int]) -> bool:
    match = _ORIGIN.fullmatch(value)
    if match is None or match[1].lower() != "http":
        return False
    port = int(match[3]) if match[3] else DEFAULT_PORT
    return (match[2].lower(), port) == own


class Guard:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def safe_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = list(message.get("headers", []))
                own_cache = any(k.lower() == b"cache-control" for k, _ in headers)
                message["headers"] = [*headers, *SAFE_HEADERS, *(() if own_cache else (NO_STORE,))]
            await send(message)

        refusal = self._refusal(scope)
        if refusal is not None:
            await _send_error(safe_send, *refusal)
            return
        try:
            await self.app(scope, receive, safe_send)
        except Exception as exc:
            log_event(
                _log,
                logging.ERROR,
                "request_failed",
                error_class=type(exc).__name__,
                location=error_location(exc.__traceback__),
            )
            if not started:
                await _send_error(safe_send, 500, ApiCode.INTERNAL_ERROR, INTERNAL_MESSAGE)

    @staticmethod
    def _refusal(scope: Scope) -> tuple[int, str, str] | None:
        headers: list[tuple[bytes, bytes]] = scope["headers"]
        hosts = [v for k, v in headers if k == b"host"]
        own = _host_of(hosts[0].decode("latin-1")) if len(hosts) == 1 else None
        if own is None:
            return (
                400,
                ApiCode.INVALID_HOST,
                "İstek yalnızca localhost ya da 127.0.0.1 adresine yapılabilir.",
            )
        origins = [v for k, v in headers if k == b"origin"]
        if origins and (len(origins) > 1 or not _origin_allowed(origins[0].decode("latin-1"), own)):
            return 403, ApiCode.FORBIDDEN_ORIGIN, "Bu kaynaktan (Origin) gelen istek kabul edilmez."
        return None


async def _send_error(send: Send, status: int, code: str, message: str) -> None:
    body = error_body(code, message)
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
