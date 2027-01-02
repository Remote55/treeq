"""The two things that stood between a public URL and a dead instance.

Neither existed. `/upload/analyze` is unauthenticated and hands its work to
run_in_threadpool, whose default pool is 40 threads, and nothing capped how
many pipeline subprocesses could be resident at once. The rate limit, which was
the only other guard, keyed on the socket peer — behind any proxy that is one
address for every caller in the world.
"""

from __future__ import annotations

import asyncio
import io
import json
import tempfile
import threading
from pathlib import Path

import anyio.to_thread
import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient

from app.core import demo_security
from app.core.demo_security import DemoGuardMiddleware, client_key
from app.main import app
from app.services.analysis_slots import AnalysisSlots
from app.services.pipeline_runner import PipelineError
from app.services.segmented_cloud_store import SegmentedCloudStore

ANALYZE = "/api/v1/upload/analyze"
PLY = (
    b"ply\nformat ascii 1.0\nelement vertex 1\n"
    b"property float x\nproperty float y\nproperty float z\n"
    b"end_header\n0 0 0\n"
)
LEGACY_RESULT = json.loads(
    (Path(__file__).resolve().parents[3] / "contracts/fixtures/legacy-assessment-v1.json")
    .read_text(encoding="utf-8")
)["base_response"]


def _scope(peer: str = "10.0.0.1", headers: list[tuple[bytes, bytes]] | None = None) -> dict:
    return {"client": (peer, 1234), "headers": headers or []}


class TestTheSlotCap:
    def test_a_free_slot_is_taken_and_given_back(self):
        slots = AnalysisSlots(1)
        assert slots.try_acquire()
        assert slots.in_flight == 1
        slots.release()
        assert slots.in_flight == 0
        assert slots.try_acquire()

    def test_the_cap_is_the_cap(self):
        slots = AnalysisSlots(2)
        assert slots.try_acquire()
        assert slots.try_acquire()
        assert not slots.try_acquire(), "a third analysis started with a cap of two"

    def test_refusal_is_immediate_rather_than_a_wait(self):
        """The property that makes 503 the right answer. If try_acquire blocked,
        a caller would sit behind a multi-minute subprocess learning nothing."""
        slots = AnalysisSlots(1)
        slots.try_acquire()
        done = threading.Event()

        def attempt() -> None:
            slots.try_acquire()
            done.set()

        threading.Thread(target=attempt, daemon=True).start()
        assert done.wait(timeout=2.0), "try_acquire blocked instead of refusing"

    def test_releasing_a_slot_nobody_held_is_an_error(self):
        """Silently absorbing it would raise the cap for the life of the
        process, which is worse than the crash it is hiding."""
        slots = AnalysisSlots(1)
        with pytest.raises(RuntimeError):
            slots.release()

    def test_a_slot_survives_concurrent_pressure(self):
        slots = AnalysisSlots(3)
        taken: list[bool] = []
        lock = threading.Lock()

        def worker() -> None:
            got = slots.try_acquire()
            with lock:
                taken.append(got)

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert sum(taken) == 3, f"cap of 3 handed out {sum(taken)} slots"


class TestTheRouteRefusesWhenFull:
    def test_analyze_returns_503_with_retry_after_when_no_slot_is_free(self, monkeypatch):
        from app.services import analysis_slots

        exhausted = AnalysisSlots(1)
        assert exhausted.try_acquire()
        monkeypatch.setattr(analysis_slots, "slots", exhausted)

        with TestClient(app) as client:
            response = client.post(ANALYZE, files={"file": ("plot.ply", PLY, "text/plain")})

        assert response.status_code == 503
        assert response.headers.get("Retry-After") == "30"

    def test_the_slot_is_returned_when_the_pipeline_fails(self, monkeypatch):
        """A leaked slot is permanent: the cap drops by one for the life of the
        process, and enough failures take the route to a standing 503."""
        from app.api.v1 import upload
        from app.services import analysis_slots
        from app.services.pipeline_runner import PipelineError

        fresh = AnalysisSlots(1)
        monkeypatch.setattr(analysis_slots, "slots", fresh)

        def boom(*_args, **_kwargs):
            raise PipelineError(public_message="nope", operator_detail="nope")

        monkeypatch.setattr(upload, "_run_pipeline_on_bytes", boom)

        with TestClient(app) as client:
            first = client.post(ANALYZE, files={"file": ("plot.ply", PLY, "text/plain")})

        assert first.status_code == 502
        assert fresh.in_flight == 0, "the failed run kept its slot"
        assert fresh.try_acquire(), "the route is now permanently one slot poorer"


async def _wait_until(predicate):
    loop = asyncio.get_running_loop()
    ready = loop.create_future()

    def poll():
        if ready.done():
            return
        if predicate():
            ready.set_result(None)
        else:
            loop.call_later(0.001, poll)

    poll()
    await asyncio.wait_for(ready, timeout=2)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline_fails", [False, True], ids=["success", "failure"])
async def test_cancelled_request_keeps_worker_slot_and_files_until_worker_finishes(
    monkeypatch, tmp_path, pipeline_fails,
):
    """A native task cancellation must not admit work beside the abandoned run."""
    from app.api.v1 import upload
    from app.services import analysis_slots

    fresh = AnalysisSlots(1)
    monkeypatch.setattr(analysis_slots, "slots", fresh)
    monkeypatch.setattr(
        upload.segmented_cloud_store, "store", SegmentedCloudStore(root=tmp_path),
    )
    started = threading.Event()
    finish = threading.Event()
    paths = {}

    def blocked_pipeline(input_path, *, input_mode, segmented_ply_out, species):
        paths.update(input=input_path, cloud=segmented_ply_out)
        segmented_ply_out.write_bytes(b"test-only-segmented-cloud")
        started.set()
        if not finish.wait(timeout=3):
            raise AssertionError("test did not release the worker")
        if pipeline_fails:
            raise PipelineError(operator_detail="controlled test failure")
        return LEGACY_RESULT

    monkeypatch.setattr(upload, "run_pipeline", blocked_pipeline)
    request = asyncio.create_task(upload.analyze_point_cloud(
        file=UploadFile(filename="tree.ply", file=io.BytesIO(PLY)), species=None,
        input_mode="plot",
    ))
    try:
        await _wait_until(started.is_set)
        request.cancel()
        # Not awaited to the end: anyio 4.13 hands the cancellation back at once
        # and 4.17 only when the worker returns. Neither may free anything early.
        await asyncio.wait({request}, timeout=0.2)

        assert not finish.is_set()
        assert fresh.in_flight == 1, "cancellation returned a still-running worker's slot"
        assert paths["input"].exists(), "cancellation removed input still owned by the worker"
        assert paths["cloud"].exists(), "cancellation removed the worker's partial artifact"
        with pytest.raises(HTTPException) as refused:
            await upload.analyze_point_cloud(
                file=UploadFile(filename="next.ply", file=io.BytesIO(PLY)), species=None,
                input_mode="plot",
            )
        assert refused.value.status_code == 503
    finally:
        finish.set()
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            await request
        if paths:
            await _wait_until(lambda: not paths["input"].exists())

    await _wait_until(lambda: fresh.in_flight == 0)
    assert not list(tmp_path.glob("*.part"))
    assert fresh.try_acquire(), "the finished worker did not return its slot"
    fresh.release()


@pytest.mark.asyncio
async def test_cancelled_request_before_thread_dispatch_returns_pending_slot(monkeypatch):
    """Cancelling while the thread pool is full must neither leak nor run later."""
    from app.api.v1 import upload
    from app.services import analysis_slots

    fresh = AnalysisSlots(1)
    monkeypatch.setattr(analysis_slots, "slots", fresh)
    pipeline_started = threading.Event()

    def must_not_run(*args, **kwargs):
        pipeline_started.set()
        raise AssertionError("cancelled pending analysis reached the pipeline")

    monkeypatch.setattr(upload, "run_pipeline", must_not_run)
    limiter = anyio.to_thread.current_default_thread_limiter()
    original_tokens = limiter.total_tokens
    limiter.total_tokens = 1
    upload_data = tempfile.SpooledTemporaryFile(max_size=1024)
    upload_data.write(PLY)
    upload_data.seek(0)
    request = None
    try:
        async with limiter:
            request = asyncio.create_task(upload.analyze_point_cloud(
                file=UploadFile(filename="tree.ply", file=upload_data), species=None,
                input_mode="plot",
            ))
            await _wait_until(lambda: fresh.in_flight == 1)
            request.cancel()
            with pytest.raises(asyncio.CancelledError):
                await request
            assert fresh.in_flight == 0
        assert not pipeline_started.is_set()
        assert fresh.try_acquire()
        fresh.release()
    finally:
        if request is not None and not request.done():
            request.cancel()
            with pytest.raises(asyncio.CancelledError):
                await request
        upload_data.close()
        limiter.total_tokens = original_tokens


@pytest.mark.asyncio
async def test_cancelled_dispatch_cannot_start_late_after_its_slot_was_returned(monkeypatch):
    """A dequeued callable may reach its thread after cancellation won the race."""
    from app.api.v1 import upload
    from app.services import analysis_slots

    fresh = AnalysisSlots(1)
    monkeypatch.setattr(analysis_slots, "slots", fresh)
    dispatch_ready = asyncio.Event()
    dispatched = []

    async def paused_dispatch(worker):
        dispatched.append(worker)
        dispatch_ready.set()
        await asyncio.Future()

    monkeypatch.setattr(upload, "run_in_threadpool", paused_dispatch)

    def late_pipeline(*args):
        raise AssertionError("late dispatch reached the pipeline")

    monkeypatch.setattr(upload, "_run_pipeline_on_bytes", late_pipeline)
    upload_data = tempfile.SpooledTemporaryFile(max_size=1024)
    upload_data.write(PLY)
    upload_data.seek(0)
    request = asyncio.create_task(upload.analyze_point_cloud(
        file=UploadFile(filename="tree.ply", file=upload_data), species=None,
        input_mode="plot",
    ))
    try:
        await asyncio.wait_for(dispatch_ready.wait(), timeout=2)
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            await request
        assert fresh.in_flight == 0
        # The real admitted callable must refuse before it creates temporary
        # files or invokes the pipeline; merely skipping a cancelled Future
        # in the thread pool does not cover this dispatch race.
        with pytest.raises(PipelineError):
            dispatched[0]()
        assert fresh.in_flight == 0
    finally:
        if not request.done():
            request.cancel()
            with pytest.raises(asyncio.CancelledError):
                await request
        upload_data.close()


class TestWhoTheRateLimitCounts:
    def test_without_a_proxy_the_socket_peer_is_the_client(self):
        assert client_key(_scope("203.0.113.9")) == "203.0.113.9"

    def test_a_forged_header_is_ignored_when_no_proxy_is_declared(self, monkeypatch):
        """Honouring it unconditionally would let one caller mint a new identity
        per request and have no limit at all."""
        monkeypatch.setattr(demo_security.settings, "TRUST_PROXY_HEADERS", False)
        scope = _scope("203.0.113.9", [(b"x-forwarded-for", b"1.2.3.4")])
        assert client_key(scope) == "203.0.113.9"

    def test_behind_a_declared_proxy_the_original_client_is_used(self, monkeypatch):
        """Without this every caller shares the proxy's address, so the limit
        applies to the whole world at once instead of to each caller."""
        monkeypatch.setattr(demo_security.settings, "TRUST_PROXY_HEADERS", True)
        scope = _scope("10.0.0.1", [(b"x-forwarded-for", b"198.51.100.7")])
        assert client_key(scope) == "198.51.100.7"

    def test_behind_two_declared_proxies_the_outer_one_names_the_client(self, monkeypatch):
        monkeypatch.setattr(demo_security.settings, "TRUST_PROXY_HEADERS", True)
        monkeypatch.setattr(demo_security.settings, "TRUSTED_PROXY_HOPS", 2)
        scope = _scope("10.0.0.1", [(b"x-forwarded-for", b"6.6.6.6, 198.51.100.7, 10.0.0.2")])
        assert client_key(scope) == "198.51.100.7"

    @pytest.mark.parametrize(
        "headers",
        [
            [(b"x-forwarded-for", b"6.6.6.6, 198.51.100.7")],
            [(b"x-forwarded-for", b"6.6.6.6"), (b"x-forwarded-for", b"198.51.100.7")],
        ],
        ids=["appended to the same header", "added as a second header"],
    )
    def test_what_the_caller_wrote_itself_is_not_believed(self, monkeypatch, headers):
        """A proxy adds the address it saw after whatever the caller sent, so
        reading the first entry gave a fresh budget to anyone who made one up."""
        monkeypatch.setattr(demo_security.settings, "TRUST_PROXY_HEADERS", True)
        assert client_key(_scope("10.0.0.1", headers)) == "198.51.100.7"

    def test_two_callers_behind_one_proxy_get_separate_budgets(self, monkeypatch):
        monkeypatch.setattr(demo_security.settings, "TRUST_PROXY_HEADERS", True)
        monkeypatch.setattr(demo_security.settings, "RATE_LIMIT_UPLOAD", 1)
        guard = DemoGuardMiddleware(app)

        first = client_key(_scope("10.0.0.1", [(b"x-forwarded-for", b"198.51.100.7")]))
        second = client_key(_scope("10.0.0.1", [(b"x-forwarded-for", b"198.51.100.8")]))

        assert guard._allow_upload(first)
        assert not guard._allow_upload(first), "the same caller was not limited"
        assert guard._allow_upload(second), "a different caller inherited the limit"

    def test_an_empty_forwarded_header_falls_back_to_the_peer(self, monkeypatch):
        monkeypatch.setattr(demo_security.settings, "TRUST_PROXY_HEADERS", True)
        scope = _scope("10.0.0.1", [(b"x-forwarded-for", b"  ")])
        assert client_key(scope) == "10.0.0.1"

    def test_the_client_table_does_not_grow_without_bound(self, monkeypatch):
        """One entry per address seen, never pruned, is a slow leak on a public
        URL — a client's entry was only cleaned up when that client returned."""
        monkeypatch.setattr(demo_security.settings, "RATE_LIMIT_UPLOAD", 5)
        guard = DemoGuardMiddleware(app)
        monkeypatch.setattr(guard, "MAX_TRACKED_CLIENTS", 16)

        for index in range(200):
            guard._allow_upload(f"198.51.100.{index}")

        assert len(guard._upload_attempts) <= 16, (
            f"tracking {len(guard._upload_attempts)} clients with a cap of 16"
        )
