"""Security contract for the ephemeral judge-demo API surface."""

import pytest
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.demo_security import (
    DemoGuardMiddleware,
    compute_readiness_hmac,
    token_matches,
)

MINIMAL_ASCII_PLY = b"""ply
format ascii 1.0
element vertex 1
property float x
property float y
property float z
end_header
0 0 0
"""


def test_token_comparison_is_constant_contract():
    assert token_matches("a" * 64, "a" * 64)
    assert not token_matches("a" * 64, "b" * 64)


@pytest.mark.parametrize(
    "invalid_token",
    ["aa" * 31, "g" * 64],
    ids=["under-256-bits", "non-hex"],
)
def test_token_comparison_rejects_weak_or_malformed_config(invalid_token):
    assert not token_matches(invalid_token, invalid_token)


@pytest.mark.parametrize(
    "provided",
    ["\xff" * 64, "ก" * 64, "café" + "a" * 60, ""],
    ids=["high-byte", "thai", "accented", "empty"],
)
def test_a_hostile_token_header_is_refused_rather_than_raising(provided):
    """The header is decoded latin-1, so any byte above 0x7f reaches this as a
    non-ASCII str. compare_digest raises TypeError on those, and the comparison
    used to run before the shape check — so a stranger could turn the pre-auth
    path into an unhandled 500, one traceback per request. Refusing is the only
    acceptable answer; crashing is not a decision."""
    assert token_matches("a" * 64, provided) is False


@pytest.mark.asyncio
async def test_a_hostile_token_header_gets_401_not_500(client, monkeypatch):
    """The same thing through the real middleware, which is where it bit."""
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", "a" * 64)

    # Raw bytes, because that is what an attacker puts on the wire and what
    # ASGI hands the middleware. httpx refuses to ascii-encode a str header,
    # which is client-side strictness the network does not share.
    response = await client.post(
        "/api/v1/upload/analyze",
        headers={b"x-treeq-demo-token": b"\xff" * 64},
        files={"file": ("plot.ply", b"ply\n", "application/octet-stream")},
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_demo_guard_rejects_missing_token(client, monkeypatch):
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", "a" * 64)
    response = await client.post(
        "/api/v1/upload/analyze",
        files={"file": ("tree.ply", MINIMAL_ASCII_PLY, "application/octet-stream")},
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}
    assert "a" * 64 not in response.text


@pytest.mark.asyncio
async def test_demo_guard_does_not_protect_liveness(client, monkeypatch):
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", "a" * 64)
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_demo_ready_returns_hmac_only_after_auth(client, monkeypatch):
    import app.api.v1.health as health_mod

    token = "a" * 64
    nonce = "b" * 64
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", token)
    monkeypatch.setattr(health_mod, "probe_pipeline_runtime", lambda timeout=30: "0.3.0")
    response = await client.get(
        "/api/v1/health/demo-ready",
        headers={
            "X-TreeQ-Demo-Token": token,
            "X-TreeQ-Demo-Challenge": nonce,
        },
    )
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "mode": "demo",
        "pipeline_version": "0.3.0",
        "challenge_hmac": "fa08c4525e4bf45cabec6ee274f10d2cd39036dd2ef57499d8a0c7a53a7be3ce",
    }
    assert response.json()["challenge_hmac"] == compute_readiness_hmac(token, nonce)
    assert token not in response.text


@pytest.mark.asyncio
async def test_demo_guard_rate_limits_authenticated_uploads_per_client(monkeypatch):
    token = "c" * 64
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", token)
    monkeypatch.setattr(settings, "RATE_LIMIT_UPLOAD", 1)

    isolated_app = FastAPI()
    isolated_app.add_middleware(DemoGuardMiddleware)

    @isolated_app.post("/api/v1/upload/analyze")
    async def accepted_upload():
        return {"accepted": True}

    transport = ASGITransport(app=isolated_app)
    async with AsyncClient(transport=transport, base_url="http://test") as isolated_client:
        headers = {"X-TreeQ-Demo-Token": token}
        first = await isolated_client.post("/api/v1/upload/analyze", headers=headers)
        limited = await isolated_client.post("/api/v1/upload/analyze", headers=headers)

    assert first.status_code == 200
    assert limited.status_code == 429
    assert limited.json() == {"detail": "Too many requests"}
    assert token not in limited.text


async def _call_run_v2_guard(monkeypatch, headers, chunks, *, run_v2_enabled=True):
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", True)
    monkeypatch.setattr(settings, "TREEQ_RUN_V2_ENABLED", run_v2_enabled, raising=False)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", "a" * 64)
    monkeypatch.setattr(settings, "RUN_V2_MAX_UPLOAD_BYTES", 1)
    consumed = 0
    app_entered = False
    messages = iter(chunks)

    async def receive():
        nonlocal consumed
        message = next(messages, {"type": "http.request", "body": b"", "more_body": False})
        consumed += 1
        return message

    async def send(_scope, _receive, respond):
        nonlocal app_entered
        app_entered = True
        try:
            while (await _receive()).get("more_body", False):
                pass
        except HTTPException as exc:
            await JSONResponse({"detail": exc.detail}, status_code=exc.status_code)(
                _scope, _receive, respond
            )
            return
        await JSONResponse({"accepted": True})(_scope, _receive, respond)

    sent = []

    async def collect(message):
        sent.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/runs/analyze",
        "headers": [(b"x-treeq-demo-token", b"a" * 64), *headers],
        "client": ("127.0.0.1", 1234),
    }
    guard = DemoGuardMiddleware(send)
    await guard(scope, receive, collect)
    start = next(message for message in sent if message["type"] == "http.response.start")
    return start["status"], consumed, app_entered


@pytest.mark.asyncio
async def test_disabled_run_v2_is_rejected_before_body_is_read(monkeypatch):
    status, consumed, app_entered = await _call_run_v2_guard(
        monkeypatch, [(b"content-length", b"999999999")], [], run_v2_enabled=False
    )

    assert status == 404
    assert consumed == 0
    assert not app_entered


@pytest.mark.asyncio
async def test_run_v2_declared_oversize_is_rejected_before_multipart_parse(monkeypatch):
    status, consumed, app_entered = await _call_run_v2_guard(
        monkeypatch, [(b"content-length", str(1 + 500 * 1024).encode("ascii"))], []
    )

    assert status == 413
    assert consumed == 0
    assert not app_entered


@pytest.mark.parametrize(
    "headers",
    [
        [(b"content-length", b"not-a-number")],
        [(b"content-length", b"0"), (b"content-length", b"0")],
    ],
    ids=["malformed", "duplicate"],
)
@pytest.mark.asyncio
async def test_run_v2_invalid_content_length_is_rejected_before_body_read(monkeypatch, headers):
    status, consumed, app_entered = await _call_run_v2_guard(monkeypatch, headers, [])

    assert status == 400
    assert consumed == 0
    assert not app_entered


@pytest.mark.asyncio
async def test_run_v2_stream_without_content_length_is_counted_as_it_arrives(monkeypatch):
    status, consumed, app_entered = await _call_run_v2_guard(
        monkeypatch,
        [],
        [
            {"type": "http.request", "body": b"a" * 65536, "more_body": True},
            {"type": "http.request", "body": b"b" * 65538, "more_body": True},
            {"type": "http.request", "body": b"c", "more_body": False},
        ],
    )

    assert status == 413
    assert consumed == 2
    assert app_entered


@pytest.mark.parametrize("oversize", [False, True], ids=["valid-multipart", "oversize-stream"])
@pytest.mark.asyncio
async def test_run_v2_stream_limit_survives_fastapi_multipart_parsing(monkeypatch, oversize):
    """The receive-layer exception must survive the real multipart/error stack.

    A synthetic downstream that catches HTTPException itself cannot prove this.
    The small control also catches a guard that rejects every streamed body.
    """
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", True)
    monkeypatch.setattr(settings, "TREEQ_RUN_V2_ENABLED", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", "a" * 64)
    monkeypatch.setattr(settings, "RUN_V2_MAX_UPLOAD_BYTES", 1)
    isolated_app = FastAPI()
    isolated_app.add_middleware(DemoGuardMiddleware)
    endpoint_entered = False
    closing_chunk_consumed = False

    @isolated_app.post("/api/v1/runs/analyze")
    async def accept_parsed_upload(file: UploadFile = File(...), request_json: str = Form(...)):
        nonlocal endpoint_entered
        endpoint_entered = True
        return {"file_bytes": len(await file.read()), "request_json": request_json}

    async def multipart_stream():
        nonlocal closing_chunk_consumed
        yield (
            b'--treeq-test\r\nContent-Disposition: form-data; name="request_json"\r\n\r\n{}\r\n'
            b'--treeq-test\r\nContent-Disposition: form-data; name="file"; filename="tree.ply"\r\n'
            b"Content-Type: application/octet-stream\r\n\r\n"
        )
        if oversize:
            # Two file chunks alone exceed the 1-byte file + 128-KiB body budget.
            yield b"x" * 65536
            yield b"x" * 65538
        else:
            yield b"x"
        closing_chunk_consumed = True
        yield b"\r\n--treeq-test--\r\n"

    async with AsyncClient(
        transport=ASGITransport(app=isolated_app), base_url="http://test"
    ) as isolated_client:
        request = isolated_client.build_request(
            "POST",
            "/api/v1/runs/analyze",
            headers={
                "X-TreeQ-Demo-Token": "a" * 64,
                "Content-Type": "multipart/form-data; boundary=treeq-test",
            },
            content=multipart_stream(),
        )
        assert "content-length" not in request.headers
        response = await isolated_client.send(request)

    if oversize:
        assert response.status_code == 413
        assert response.json() == {"detail": "Upload too large"}
        assert not endpoint_entered
        assert not closing_chunk_consumed
    else:
        assert response.status_code == 200
        assert response.json() == {"file_bytes": 1, "request_json": "{}"}
        assert endpoint_entered
        assert closing_chunk_consumed
