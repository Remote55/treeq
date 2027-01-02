"""/health/pipeline — the probe that answers the question /health cannot.

The API image shipped for months without the ML pipeline in it. It started,
answered /health with {"status": "ok"}, and failed every analysis. The only
endpoint that checked otherwise was /health/demo-ready, which is gated behind
demo mode — off in any public deployment. So the one question worth asking about
a fresh deployment had no way to be asked.
"""

from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace

import pytest

from app.api.v1 import health as health_module
from app.services.pipeline_runner import PipelineError


@pytest.fixture(autouse=True)
def clear_probe_cache():
    health_module._pipeline_probe = None
    health_module._pipeline_probe_failure = None
    health_module._pipeline_probe_future = None
    yield
    health_module._pipeline_probe = None
    health_module._pipeline_probe_failure = None
    health_module._pipeline_probe_future = None


@pytest.mark.asyncio
async def test_reports_the_pipeline_version_when_the_runtime_is_reachable(client, monkeypatch):
    monkeypatch.setattr(health_module, "probe_pipeline_runtime", lambda: "0.4.0")

    response = await client.get("/api/v1/health/pipeline")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "pipeline_version": "0.4.0",
        "cached": "false",
    }


@pytest.mark.asyncio
async def test_503s_when_the_pipeline_is_missing_from_the_image(client, monkeypatch):
    def missing():
        raise PipelineError(operator_detail="No module named 'pipeline' at /app/services/ml")

    monkeypatch.setattr(health_module, "probe_pipeline_runtime", missing)

    response = await client.get("/api/v1/health/pipeline")

    assert response.status_code == 503


@pytest.mark.asyncio
async def test_the_failure_does_not_leak_operator_detail(client, monkeypatch):
    def missing():
        raise PipelineError(
            operator_detail="Traceback: /home/someone/secret/path/pipeline/main.py"
        )

    monkeypatch.setattr(health_module, "probe_pipeline_runtime", missing)

    response = await client.get("/api/v1/health/pipeline")

    assert "secret" not in response.text
    assert "Traceback" not in response.text


@pytest.mark.asyncio
async def test_needs_no_token_and_works_with_demo_mode_off(client, monkeypatch):
    """A readiness probe nobody can reach is not a readiness probe."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", False)
    monkeypatch.setattr(health_module, "probe_pipeline_runtime", lambda: "0.4.0")

    response = await client.get("/api/v1/health/pipeline")

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_a_success_is_cached_so_the_endpoint_is_not_a_subprocess_gun(
    client, monkeypatch
):
    calls: list[int] = []

    def probe():
        calls.append(1)
        return "0.4.0"

    monkeypatch.setattr(health_module, "probe_pipeline_runtime", probe)

    first = await client.get("/api/v1/health/pipeline")
    second = await client.get("/api/v1/health/pipeline")

    assert len(calls) == 1, "each call started a Python subprocess"
    assert first.json()["cached"] == "false"
    assert second.json()["cached"] == "true"


@pytest.mark.asyncio
async def test_a_failure_is_cached_briefly_then_the_runtime_can_recover(client, monkeypatch):
    """Repeated failures cannot launch a subprocess on every public request."""
    calls: list[int] = []
    outcomes = iter([PipelineError(operator_detail="boom"), None])
    now = [100.0]
    monkeypatch.setattr(health_module, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def probe():
        calls.append(1)
        outcome = next(outcomes)
        if outcome is not None:
            raise outcome
        return "0.4.0"

    monkeypatch.setattr(health_module, "probe_pipeline_runtime", probe)

    assert (await client.get("/api/v1/health/pipeline")).status_code == 503
    for _ in range(5):
        assert (await client.get("/api/v1/health/pipeline")).status_code == 503
    assert len(calls) == 1
    now[0] = 104.99
    assert (await client.get("/api/v1/health/pipeline")).status_code == 503
    assert len(calls) == 1

    now[0] = 105.0
    recovered = await client.get("/api/v1/health/pipeline")
    assert recovered.status_code == 200
    assert len(calls) == 2, "the expired failure cache prevented recovery"
    assert recovered.json() == {
        "status": "ok",
        "pipeline_version": "0.4.0",
        "cached": "false",
    }


@pytest.mark.asyncio
async def test_three_cold_requests_share_one_runtime_probe(client, monkeypatch):
    calls = []
    barrier = threading.Barrier(3)

    def probe():
        calls.append(1)
        # Without single-flight, three workers reach this together. One owned
        # worker times out its tiny barrier and still returns a valid version.
        try:
            barrier.wait(timeout=0.05)
        except threading.BrokenBarrierError:
            pass
        return "0.4.0"

    monkeypatch.setattr(health_module, "probe_pipeline_runtime", probe)
    responses = await asyncio.gather(*(
        client.get("/api/v1/health/pipeline") for _ in range(3)
    ))

    assert all(response.status_code == 200 for response in responses)
    assert all(response.json()["pipeline_version"] == "0.4.0" for response in responses)
    assert len(calls) == 1, "cold readiness requests launched concurrent probes"


@pytest.mark.asyncio
@pytest.mark.parametrize("probe_fails", [False, True], ids=["success", "failure"])
async def test_cancelled_caller_does_not_release_the_running_probe(
    client, monkeypatch, probe_fails,
):
    loop = asyncio.get_running_loop()
    started = asyncio.Event()
    finish = threading.Event()
    calls = []

    def probe():
        calls.append(1)
        loop.call_soon_threadsafe(started.set)
        if not finish.wait(timeout=3):
            raise AssertionError("test did not release the probe")
        if probe_fails:
            raise PipelineError(operator_detail="controlled probe failure")
        return "0.4.0"

    monkeypatch.setattr(health_module, "probe_pipeline_runtime", probe)
    first = asyncio.create_task(client.get("/api/v1/health/pipeline"))
    followers = []
    try:
        await asyncio.wait_for(started.wait(), timeout=2)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        followers = [asyncio.create_task(client.get("/api/v1/health/pipeline")) for _ in range(2)]
        await asyncio.sleep(0.02)
        assert len(calls) == 1, "cancellation let another probe start beside the running worker"
    finally:
        finish.set()
        if not first.done():
            first.cancel()
        responses = await asyncio.gather(*followers, return_exceptions=True)
        await asyncio.gather(first, return_exceptions=True)

    assert len(calls) == 1
    expected_status = 503 if probe_fails else 200
    assert all(response.status_code == expected_status for response in responses)
    cached = await client.get("/api/v1/health/pipeline")
    assert cached.status_code == expected_status
    assert len(calls) == 1, "completion did not publish the probe's cached outcome"


@pytest.mark.asyncio
async def test_public_and_demo_readiness_share_probe_and_keep_challenge_hmac(client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", "a" * 64)
    calls = []
    barrier = threading.Barrier(2)

    def probe(timeout=30):
        calls.append(1)
        try:
            barrier.wait(timeout=0.05)
        except threading.BrokenBarrierError:
            pass
        return "0.3.0"

    monkeypatch.setattr(health_module, "probe_pipeline_runtime", probe)
    public, demo = await asyncio.gather(
        client.get("/api/v1/health/pipeline"),
        client.get("/api/v1/health/demo-ready", headers={
            "X-TreeQ-Demo-Token": "a" * 64,
            "X-TreeQ-Demo-Challenge": "b" * 64,
        }),
    )

    assert public.status_code == demo.status_code == 200
    assert public.json()["pipeline_version"] == "0.3.0"
    assert demo.json() == {
        "status": "ready",
        "mode": "demo",
        "pipeline_version": "0.3.0",
        "challenge_hmac": "fa08c4525e4bf45cabec6ee274f10d2cd39036dd2ef57499d8a0c7a53a7be3ce",
    }
    assert len(calls) == 1, "demo-ready bypassed the shared probe admission"


@pytest.mark.asyncio
async def test_unexpected_probe_failure_is_refused_and_uses_the_same_backoff(client, monkeypatch):
    """A bad runtime configuration must not leave single-flight without backoff."""
    calls = []

    def invalid_runtime():
        calls.append(1)
        raise ValueError("private runtime configuration")

    monkeypatch.setattr(health_module, "probe_pipeline_runtime", invalid_runtime)
    for _ in range(3):
        response = await client.get("/api/v1/health/pipeline")
        assert response.status_code == 503
        assert response.json() == {"detail": "ML pipeline is not reachable from this deployment"}
        assert "private" not in response.text
    assert len(calls) == 1
