"""The upload cap has to bound what is taken in, not only what is kept.

FastAPI parses a multipart body before the route function runs. A limit checked
inside the route is therefore checked after every byte has already arrived: with
a 1 MB cap, POST /upload/analyze took in all 60 MB of an oversize upload and
only then answered 413. /runs/analyze was bounded in the middleware; the public
route beside it was not.

These drive the real application, CORS and request-id layers included, and count
what it asks the client for. The status code alone cannot tell the two apart.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from starlette.routing import Match

from app.core.config import settings
from app.core.demo_security import has_control_character, is_protected_path
from app.main import app

UPLOAD = "/api/v1/upload/analyze"
RUN_V2 = "/api/v1/runs/analyze"
TOKEN = "a" * 64
MIB = 1024 * 1024
CHUNK = 65536
#: What the guard allows on top of the file for form fields and part headers.
FRAMING = 128 * 1024
ORIGIN = settings.CORS_ORIGINS_LIST[0]

BUNDLE = Path(__file__).resolve().parents[3] / "contracts/fixtures/run-bundle-v1.json"
REQUEST_JSON = json.dumps(
    json.loads(BUNDLE.read_text(encoding="utf-8"))["base"]["report"]["request"]
).encode()

PART = (
    b'--XX\r\nContent-Disposition: form-data; name="request_json"\r\n\r\n' + REQUEST_JSON + b"\r\n"
    b"--XX\r\nContent-Disposition: form-data; "
    b'name="file"; filename="a.ply"\r\nContent-Type: application/octet-stream\r\n\r\n'
)
END = b"\r\n--XX--\r\n"


@dataclass
class Exchange:
    """One request, and how much of its body the application asked for."""

    status: int = 0
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""
    reads: int = 0
    taken: int = 0


async def call(
    path: str,
    *,
    file_bytes: int = 0,
    headers: tuple[tuple[bytes, bytes], ...] = (),
    method: str = "POST",
    chunk: int = CHUNK,
) -> Exchange:
    """Send one file as a multipart body, a chunk at a time, over raw ASGI."""
    seen = Exchange()

    def chunks():
        yield PART
        left = file_bytes
        while left:
            size = min(left, chunk)
            left -= size
            yield b"0" * size
        yield END

    stream = chunks()

    async def receive() -> dict[str, Any]:
        seen.reads += 1
        body = next(stream, None)
        if body is None:
            return {"type": "http.disconnect"}
        seen.taken += len(body)
        return {"type": "http.request", "body": body, "more_body": body is not END}

    async def send(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            seen.status = message["status"]
            seen.headers = {k.decode(): v.decode() for k, v in message["headers"]}
        else:
            seen.body += message.get("body", b"")

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "scheme": "http",
        "server": ("test", 80),
        "client": ("192.0.2.1", 1),
        "headers": [
            (b"host", b"test"),
            (b"origin", ORIGIN.encode()),
            (b"x-treeq-demo-token", TOKEN.encode()),
            (b"content-type", b"multipart/form-data; boundary=XX"),
            *headers,
        ],
    }
    await app(scope, receive, send)
    return seen


@pytest.fixture(params=["upload, demo mode off", "upload, demo mode on", "run v2"])
def bounded_path(request, monkeypatch) -> str:
    """Every route that takes a file, in every mode it can be reached in."""
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", request.param != "upload, demo mode off")
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "RATE_LIMIT_UPLOAD", 100)
    monkeypatch.setattr(settings, "TREEQ_RUN_V2_ENABLED", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_MAX_UPLOAD_SIZE_MB", 1)
    monkeypatch.setattr(settings, "RUN_V2_MAX_UPLOAD_BYTES", MIB)
    return RUN_V2 if request.param == "run v2" else UPLOAD


@pytest.mark.asyncio
async def test_a_chunked_body_is_refused_at_the_cap_not_at_its_end(bounded_path):
    """No Content-Length, so nothing but counting can stop it."""
    seen = await call(bounded_path, file_bytes=20 * MIB)

    assert seen.status == 413
    assert seen.taken <= MIB + FRAMING + CHUNK
    assert seen.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.asyncio
async def test_a_declared_oversize_body_is_refused_without_reading_any(bounded_path):
    declared = str(MIB + FRAMING + 1).encode()
    seen = await call(bounded_path, file_bytes=20 * MIB, headers=((b"content-length", declared),))

    assert (seen.status, seen.reads) == (413, 0)
    assert seen.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.parametrize("suffix", ["\n", "\r", "\x00", "\x7f"])
@pytest.mark.asyncio
async def test_a_control_character_in_the_path_does_not_go_round_the_guard(
    bounded_path, monkeypatch, suffix
):
    """`%0A` after the path used to. A route regex ends in `$`, which also
    matches before a final newline, so the route answered a path the guard did
    not recognise: no token, no rate limit and no size cap."""
    monkeypatch.setattr(settings, "RATE_LIMIT_UPLOAD", 0)

    seen = await call(bounded_path + suffix, file_bytes=20 * MIB)

    assert (seen.status, seen.reads) == (404, 0)


def _is_answered(path: str, method: str) -> bool:
    """Ask the router itself. `app.routes` stopped listing included routes one by
    one in newer FastAPI releases, so reading `.path` off it can find nothing."""
    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "root_path": "",
        "headers": [],
        "query_string": b"",
    }
    return any(route.matches(scope)[0] is Match.FULL for route in app.routes)


def test_every_path_a_guarded_route_answers_is_one_the_guard_knows():
    """Whatever spelling the router accepts, the guard has to accept too."""
    guarded = [
        (path.replace("{cloud_id}", "x"), method.upper())
        for path, operations in app.openapi()["paths"].items()
        if is_protected_path(path)
        for method in operations
    ]
    assert len(guarded) == 4

    for path, method in guarded:
        assert _is_answered(path, method), path
        for extra in map(chr, range(256)):
            spelling = path + extra
            if _is_answered(spelling, method):
                assert is_protected_path(spelling) or has_control_character(spelling), repr(
                    spelling
                )


@pytest.mark.parametrize(
    "lengths",
    [(b"12x",), (b"",), (b"-1",), (b"+1",), (b"1_0",), (b"10", b"10"), (b"10", b"99999999")],
    ids=["letters", "empty", "negative", "plus", "underscore", "repeated", "conflicting"],
)
@pytest.mark.asyncio
async def test_an_unusable_content_length_is_refused_without_reading(bounded_path, lengths):
    seen = await call(
        bounded_path, file_bytes=10, headers=tuple((b"content-length", v) for v in lengths)
    )

    assert (seen.status, seen.reads) == (400, 0)
    assert seen.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.asyncio
async def test_a_small_declared_length_does_not_switch_the_counting_off(bounded_path):
    """A server should hold a client to its own header. This does not rely on it."""
    seen = await call(bounded_path, file_bytes=20 * MIB, headers=((b"content-length", b"10"),))

    assert seen.status == 413
    assert seen.taken <= MIB + FRAMING + CHUNK


@pytest.mark.asyncio
async def test_a_file_of_exactly_the_cap_reaches_validation(bounded_path):
    """The allowance is for the multipart framing. Without it a file at the
    documented limit would be refused for the size of its own part headers."""
    at_cap = await call(bounded_path, file_bytes=MIB)
    over = await call(bounded_path, file_bytes=MIB + 1)

    # Zeros are not a PLY, and being told so means the size checks were passed.
    assert json.loads(at_cap.body)["detail"] in {
        "Invalid PLY header",
        "Input rejected by isolated protocol",
    }
    assert over.status == 413


@pytest.mark.asyncio
async def test_each_route_is_held_to_its_own_cap(monkeypatch):
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "TREEQ_RUN_V2_ENABLED", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_MAX_UPLOAD_SIZE_MB", 3)
    monkeypatch.setattr(settings, "RUN_V2_MAX_UPLOAD_BYTES", MIB)

    run_v2 = await call(RUN_V2, file_bytes=2 * MIB)
    upload = await call(UPLOAD, file_bytes=2 * MIB)

    assert run_v2.status == 413
    assert run_v2.taken <= MIB + FRAMING + CHUNK
    assert upload.status == 400, "a file under the upload cap was held to the Run v2 one"


@pytest.mark.parametrize("demo_mode", [False, True])
@pytest.mark.asyncio
async def test_a_disabled_run_v2_says_404_before_the_body(monkeypatch, demo_mode):
    """Ahead of the size checks, or a 413 would say the route exists."""
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", demo_mode)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "TREEQ_RUN_V2_ENABLED", not demo_mode)

    seen = await call(RUN_V2, file_bytes=20 * MIB, headers=((b"content-length", b"999999999999"),))

    assert (seen.status, seen.reads) == (404, 0)
