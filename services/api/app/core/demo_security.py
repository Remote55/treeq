"""Authentication and rate limiting for the ephemeral judge demo."""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings

_PROTECTED_PATHS = {
    "/api/v1/upload/analyze",
    "/api/v1/runs/analyze",
    "/api/v1/health/demo-ready",
}
# Paths whose last segment is an id, so they cannot be matched exactly. The
# segmented-cloud download carries the same data the analysis did and must sit
# behind the same token; without this an id would be a public download link.
_PROTECTED_PREFIXES = ("/api/v1/upload/segmented/",)
_UPLOAD_PATH = "/api/v1/upload/analyze"
_RUN_V2_PATH = "/api/v1/runs/analyze"

#: Every route that takes a file, and the largest file it accepts. Read at
#: request time, like every other setting in this module.
_UPLOAD_CAPS: dict[str, Callable[[], int]] = {
    _UPLOAD_PATH: lambda: settings.ANALYZE_UPLOAD_CAP_BYTES,
    _RUN_V2_PATH: lambda: settings.RUN_V2_UPLOAD_CAP_BYTES,
}
#: Form fields and part headers that come with the file. Run v2's request_json
#: is the largest of them, at 16 KiB.
_MULTIPART_OVERHEAD_BYTES = 128 * 1024


def is_protected_path(path: str) -> bool:
    """Whether the demo token is required for this request path."""
    return path in _PROTECTED_PATHS or path.startswith(_PROTECTED_PREFIXES)


def has_control_character(path: str) -> bool:
    """Whether a decoded path holds a character no real path here has."""
    return any(ord(character) < 0x20 or ord(character) == 0x7F for character in path)


def _is_strong_hex_token(token: str) -> bool:
    if len(token) < 64 or len(token) % 2:
        return False
    try:
        decoded = bytes.fromhex(token)
    except ValueError:
        return False
    return len(decoded) >= 32 and len(token) == len(decoded) * 2


def token_matches(expected: str, provided: str) -> bool:
    """Compare demo tokens only when both contain at least 256 bits of hex.

    Both operands are shape-checked before the comparison, not after. The
    header arrives decoded as latin-1, so any byte above 0x7f produces a str
    that CPython's compare_digest refuses outright:

        TypeError: comparing strings with non-ASCII characters is not supported

    Written as `compare_digest(...) and _is_strong_hex_token(provided)`, the
    comparison ran first and that TypeError escaped as an unhandled 500 from
    the pre-auth path — reachable by anyone, one traceback per request. It
    failed closed, but a crash is not a decision.

    Checking the shape first leaks only whether the caller sent well-formed
    hex, which is not the secret; compare_digest still guards the value.
    """
    if not _is_strong_hex_token(expected) or not _is_strong_hex_token(provided):
        return False
    return hmac.compare_digest(expected, provided)


def compute_readiness_hmac(token: str, nonce: str) -> str:
    """Bind a caller-provided readiness challenge to the configured demo token."""
    return hmac.new(bytes.fromhex(token), nonce.encode("ascii"), hashlib.sha256).hexdigest()


def client_key(scope: Scope) -> str:
    """The address to rate-limit by.

    ``scope["client"]`` is the socket peer. Behind Railway, Fly, HF Spaces or
    Cloudflare that is the proxy, not the caller, so keying on it puts every
    user of a deployed service into ONE bucket — RATE_LIMIT_UPLOAD for the whole
    world, where the first caller starves the rest.

    X-Forwarded-For fixes that and is caller-controlled, so it is only read when
    the operator states that a proxy is in front. Otherwise anyone could send a
    fresh value per request and have no limit at all.

    The same holds for the start of the header when there is a proxy: each one
    adds the address it saw to the end of whatever it was sent. So the client is
    counted from the right, one entry for each proxy the operator runs.
    """
    peer = str((scope.get("client") or ("unknown", 0))[0])
    if not settings.TRUST_PROXY_HEADERS:
        return peer
    seen = [
        address.strip()
        for key, value in scope.get("headers", [])
        if key.lower() == b"x-forwarded-for"
        for address in value.decode("latin-1").split(",")
        if address.strip()
    ]
    return seen[-min(max(settings.TRUSTED_PROXY_HOPS, 1), len(seen))] if seen else peer


def _refuse_declared_size(scope: Scope, max_body_bytes: int) -> JSONResponse | None:
    """The refusal a Content-Length earns on its own, before any body is read."""
    lengths = [
        value.strip() for key, value in scope.get("headers", []) if key.lower() == b"content-length"
    ]
    if not lengths:
        return None
    # isdigit on bytes is ASCII only, so "+1", "-1" and "1_0" are all refused.
    if len(lengths) > 1 or not lengths[0].isdigit():
        return JSONResponse(status_code=400, content={"detail": "Invalid request size"})
    if len(lengths[0]) > 20 or int(lengths[0]) > max_body_bytes:
        return JSONResponse(status_code=413, content={"detail": "Upload too large"})
    return None


def _bounded_receive(receive: Receive, max_body_bytes: int) -> Receive:
    """Count the body as it arrives: a chunked one declares no size at all."""
    received_bytes = 0

    async def bounded() -> Message:
        nonlocal received_bytes
        message = await receive()
        if message.get("type") == "http.request":
            received_bytes += len(message.get("body", b""))
            if received_bytes > max_body_bytes:
                # HTTPException is handled by Starlette's exception layer
                # while FastAPI parses the multipart body.
                raise HTTPException(status_code=413, detail="Upload too large")
        return message

    return bounded


class DemoGuardMiddleware:
    """Protect only the judge-demo readiness and synchronous upload routes."""

    #: Distinct clients tracked at once. Without a bound the table grows by one
    #: entry per address seen and never shrinks — a slow leak on a public URL,
    #: since a client's entry was only pruned when that same client returned.
    #:
    #: Expiry alone cannot bound it: a burst of addresses that are all recent
    #: leaves nothing to expire, so the table has to evict as well. Eviction is
    #: least-recently-seen, which means flushing a victim's budget takes
    #: MAX_TRACKED_CLIENTS distinct addresses inside the 60 s window rather than
    #: a couple. That trade is inherent to bounding the table at all, and an
    #: unbounded one is the worse answer.
    MAX_TRACKED_CLIENTS = 4096

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._upload_attempts: OrderedDict[str, deque[float]] = OrderedDict()
        self._rate_lock = threading.Lock()

    def _allow_upload(self, client: str) -> bool:
        now = time.monotonic()
        cutoff = now - 60
        limit = settings.RATE_LIMIT_UPLOAD
        with self._rate_lock:
            attempts = self._upload_attempts.get(client)
            if attempts is None:
                attempts = deque()
                self._upload_attempts[client] = attempts
                if len(self._upload_attempts) > self.MAX_TRACKED_CLIENTS:
                    # Cheap first: drop whatever has aged out. Only if that
                    # frees nothing does anyone lose a live budget.
                    for key in [
                        key
                        for key, seen in self._upload_attempts.items()
                        if key != client and (not seen or seen[-1] <= cutoff)
                    ]:
                        del self._upload_attempts[key]
                while len(self._upload_attempts) > self.MAX_TRACKED_CLIENTS:
                    self._upload_attempts.popitem(last=False)
            self._upload_attempts.move_to_end(client)

            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            if limit <= 0 or len(attempts) >= limit:
                return False
            attempts.append(now)
            return True

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        # The guard compares paths exactly and the router does not: its regex
        # ends in `$`, which also matches before a final newline, so "%0A" after
        # an upload path reached the route and none of the checks below.
        if has_control_character(path):
            response = JSONResponse(status_code=404, content={"detail": "Not found"})
            await response(scope, receive, send)
            return
        if path == _RUN_V2_PATH and not (
            settings.TREEQ_DEMO_MODE and settings.TREEQ_RUN_V2_ENABLED
        ):
            response = JSONResponse(status_code=404, content={"detail": "Not found"})
            await response(scope, receive, send)
            return
        if not is_protected_path(path):
            await self.app(scope, receive, send)
            return

        # The token gates WHO may call this. It is only meaningful in demo mode,
        # where a URL is handed out deliberately.
        if settings.TREEQ_DEMO_MODE:
            headers = {key.lower(): value for key, value in scope.get("headers", [])}
            provided = headers.get(b"x-treeq-demo-token", b"").decode("latin-1")
            if not token_matches(settings.TREEQ_DEMO_TOKEN, provided):
                response = JSONResponse(status_code=401, content={"detail": "Unauthorized"})
                await response(scope, receive, send)
                return

        # The rate limit is a different question - how much work one caller may
        # ask for - and the answer does not depend on whether a token was
        # checked. This used to sit inside the demo-mode branch, so turning demo
        # mode off removed the limit along with the token, on the one route that
        # runs a multi-minute subprocess. Analysis is unauthenticated either way,
        # so with the limit gone a single anonymous caller could hold the
        # instance indefinitely.
        if scope.get("method") == "POST" and path in _UPLOAD_CAPS:
            if not self._allow_upload(client_key(scope)):
                response = JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests"},
                )
                await response(scope, receive, send)
                return

            # Bounded here because FastAPI parses the whole multipart body before
            # the route runs. A cap checked only in the route refuses an oversize
            # upload after taking in all of it.
            max_body_bytes = _UPLOAD_CAPS[path]() + _MULTIPART_OVERHEAD_BYTES
            refusal = _refuse_declared_size(scope, max_body_bytes)
            if refusal is not None:
                await refusal(scope, receive, send)
                return
            receive = _bounded_receive(receive, max_body_bytes)

        await self.app(scope, receive, send)
