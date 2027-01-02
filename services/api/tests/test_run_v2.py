"""V2 dispatch, binding and request-owned lifecycle using tiny inputs."""

import asyncio
import io
import json
import threading
import uuid
from pathlib import Path

import pytest
from fastapi import UploadFile
from treeq_contracts import RunRequest

from app.core.config import settings
from app.services import analysis_slots

ROOT = Path(__file__).resolve().parents[3]
TOKEN = "ab" * 32
DATA = b"ply\nformat ascii 1.0\nelement vertex 2\nproperty double x\nproperty double y\nproperty double z\nend_header\n0 0 0\n0 0 4\n"


def fixture_bundle():
    return json.loads((ROOT / "contracts/fixtures/run-bundle-v1.json").read_text())["base"]


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "TREEQ_DEMO_MODE", True)
    monkeypatch.setattr(settings, "TREEQ_DEMO_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "TREEQ_RUN_V2_ENABLED", True, raising=False)
    monkeypatch.setattr(analysis_slots, "slots", analysis_slots.AnalysisSlots(1))


async def post(client, *, data=DATA, metadata=None, token=TOKEN):
    return await client.post(
        "/api/v1/runs/analyze",
        headers={"X-TreeQ-Demo-Token": token},
        data={"request_json": json.dumps(metadata or fixture_bundle()["report"]["request"])},
        files={"file": ("tree.ply", data, "application/octet-stream")},
    )


@pytest.mark.asyncio
async def test_v2_is_not_exposed_without_explicit_demo_enablement(client):
    response = await post(client)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_v2_requires_demo_token(client, enabled):
    response = await post(client, token="invalid")
    assert response.status_code == 401
    assert analysis_slots.slots.in_flight == 0


@pytest.mark.asyncio
async def test_real_cli_scientific_refusal_is_a_bound_successful_bundle(
    client, enabled, monkeypatch
):
    from app.services import run_v2

    monkeypatch.setattr(
        run_v2.uuid, "uuid4", lambda: uuid.UUID("00000000-0000-0000-0000-000000000001")
    )
    response = await post(client)
    assert response.status_code == 200, response.text
    bundle = response.json()
    assert bundle["schema_version"] == "treeq.run-bundle.v1"
    assert bundle["report"]["execution"] == "completed"
    assert bundle["report"]["completeness"] == "refused"
    assert {q["name"]: q["value"] for q in bundle["report"]["quantities"]} == {
        "observed_vertical_extent": 4,
        "total_height": None,
    }
    assert analysis_slots.slots.in_flight == 0


@pytest.mark.asyncio
async def test_bad_cloud_is_422_and_releases_admission(client, enabled):
    response = await post(client, data=b"not a cloud")
    assert response.status_code == 422
    assert analysis_slots.slots.in_flight == 0


@pytest.mark.asyncio
async def test_invalid_context_does_not_start_compute(client, enabled):
    response = await post(client, metadata={"units": "guess"})
    assert response.status_code == 422
    assert analysis_slots.slots.in_flight == 0


@pytest.mark.asyncio
async def test_bad_producer_bundle_is_502_not_published(client, enabled, monkeypatch):
    from app.services import run_v2

    class InvalidProducer:
        @classmethod
        def start(cls, command, **_kwargs):
            output = Path(command[command.index("--output") + 1])
            output.write_text('{"schema_version":"forged"}')
            return cls()

        def poll(self):
            return 0

        def stop_and_wait(self):
            pass

    monkeypatch.setattr(run_v2, "OwnedProcess", InvalidProducer)
    response = await post(client)
    assert response.status_code == 502
    assert analysis_slots.slots.in_flight == 0


@pytest.mark.asyncio
async def test_temporary_root_failure_releases_admission(enabled, monkeypatch):
    from app.services import run_v2

    def fail_temporary_root():
        raise OSError("Synthetic temporary root failure")

    monkeypatch.setattr(run_v2.tempfile, "gettempdir", fail_temporary_root)
    request = RunRequest.model_validate(fixture_bundle()["report"]["request"])
    with pytest.raises(OSError, match="Synthetic temporary root failure"):
        await run_v2.run_uploaded_isolated(
            UploadFile(filename="tree.ply", file=io.BytesIO(DATA)),
            request,
        )
    assert analysis_slots.slots.in_flight == 0


@pytest.mark.asyncio
async def test_staging_resolution_failure_cleans_scratch_and_releases_admission(
    enabled,
    monkeypatch,
    tmp_path,
):
    from app.services import run_v2

    original_resolve = Path.resolve
    failed_once = False

    def fail_first_stage_resolution(path, *args, **kwargs):
        nonlocal failed_once
        if path.name.startswith("treeq-run-") and not failed_once:
            failed_once = True
            raise OSError("Synthetic staging resolution failure")
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(run_v2.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(Path, "resolve", fail_first_stage_resolution)
    request = RunRequest.model_validate(fixture_bundle()["report"]["request"])
    with pytest.raises(OSError, match="Synthetic staging resolution failure"):
        await run_v2.run_uploaded_isolated(
            UploadFile(filename="tree.ply", file=io.BytesIO(DATA)),
            request,
        )
    assert failed_once
    assert analysis_slots.slots.in_flight == 0
    assert list(tmp_path.iterdir()) == []


@pytest.mark.asyncio
async def test_cancellation_during_stage_resolution_keeps_scratch_owned(
    enabled,
    monkeypatch,
    tmp_path,
):
    from app.services import run_v2

    original_resolve = Path.resolve
    entered = threading.Event()
    finish = threading.Event()
    probe_finished = threading.Event()

    def pause_first_stage_resolution(path, *args, **kwargs):
        if path.name.startswith("treeq-run-") and not entered.is_set():
            entered.set()
            try:
                assert finish.wait(3), "Test must unblock the read-only path probe"
                return original_resolve(path, *args, **kwargs)
            finally:
                probe_finished.set()
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(run_v2.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(Path, "resolve", pause_first_stage_resolution)
    request = RunRequest.model_validate(fixture_bundle()["report"]["request"])
    task = asyncio.create_task(
        run_v2.run_uploaded_isolated(
            UploadFile(filename="tree.ply", file=io.BytesIO(DATA)),
            request,
        )
    )
    try:
        for _ in range(200):
            if entered.is_set():
                break
            await asyncio.sleep(0.01)
        assert entered.is_set()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert analysis_slots.slots.in_flight == 0
        assert list(tmp_path.iterdir()) == []
    finally:
        finish.set()
        if not task.done():
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        if entered.is_set():
            assert await asyncio.to_thread(probe_finished.wait, 3), "Path probe must finish"


@pytest.mark.asyncio
async def test_repeated_cancellation_waits_cleanup_before_releasing_slot(
    client, enabled, monkeypatch
):
    from app.services import run_v2

    entered = threading.Event()
    finish = threading.Event()
    started = threading.Event()

    class SlowCleanup:
        @classmethod
        def start(cls, _command, **_kwargs):
            started.set()
            return cls()

        def poll(self):
            return None

        def stop_and_wait(self):
            entered.set()
            assert finish.wait(3), "Test must unblock owned cleanup"

    monkeypatch.setattr(run_v2, "OwnedProcess", SlowCleanup)
    task = asyncio.create_task(post(client))
    try:
        for _ in range(200):
            if started.is_set():
                break
            await asyncio.sleep(0.01)
        assert started.is_set()
        task.cancel()
        for _ in range(200):
            if entered.is_set():
                break
            await asyncio.sleep(0.01)
        assert entered.is_set()
        task.cancel()
        await asyncio.sleep(0.03)
        assert not task.done()
        assert analysis_slots.slots.in_flight == 1
    finally:
        finish.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert analysis_slots.slots.in_flight == 0
