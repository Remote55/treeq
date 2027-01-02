"""Bound isolated dispatch with request-owned process cleanup before release."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from treeq_contracts import RunRequest
from treeq_contracts.bundle import RunBundle, parse_run_bundle

from app.core.config import settings
from app.services import analysis_slots
from app.services.owned_process import OwnedProcess, ProcessOwnershipError
from app.services.pipeline_runner import _child_env, _ml_dir, _ml_python
from app.services.upload_validation import read_upload_limited

logger = logging.getLogger(__name__)


async def run_uploaded_isolated(file: UploadFile, request: RunRequest) -> RunBundle:
    slots = analysis_slots.slots
    if not slots.try_acquire():
        raise HTTPException(503, "Analysis capacity is busy", headers={"Retry-After": "30"})
    process: OwnedProcess | None = None
    stage: Path | None = None
    cleanup_safe = True
    cancelled_during_cleanup = False
    try:
        temporary_root = await asyncio.to_thread(Path(tempfile.gettempdir()).resolve)
        data = await read_upload_limited(
            file,
            min(
                settings.RUN_V2_MAX_UPLOAD_BYTES,
                settings.MAX_UPLOAD_SIZE_BYTES,
                settings.TREEQ_DEMO_MAX_UPLOAD_SIZE_BYTES,
            ),
        )
        if not data or Path(file.filename or "").suffix.lower() != ".ply":
            raise HTTPException(422, "A non-empty ASCII PLY input is required")
        original_hash = hashlib.sha256(data).hexdigest()
        # Own the raw directory before the cancellable resolution probe. If
        # resolution fails or the caller cancels, finally can still remove it.
        stage = Path(tempfile.mkdtemp(prefix="treeq-run-", dir=temporary_root))
        stage = await asyncio.to_thread(stage.resolve)
        if stage.parent != temporary_root or not stage.name.startswith("treeq-run-"):
            raise RuntimeError("Invalid service staging scope")
        input_path, request_path = stage / "input.ply", stage / "request.json"
        output_path, limits_path = stage / "bundle.json", stage / "limits.json"
        input_path.write_bytes(data)
        request_path.write_text(request.model_dump_json(), encoding="utf-8")
        limits = {
            "max_file_bytes": min(settings.RUN_V2_MAX_UPLOAD_BYTES, len(data) + 1),
            "max_header_bytes": 65536,
            "max_line_bytes": 4096,
            "max_source_points": settings.RUN_V2_MAX_SOURCE_POINTS,
            "max_analysed_points": settings.RUN_V2_MAX_ANALYSED_POINTS,
        }
        limits_path.write_text(json.dumps(limits), encoding="ascii")
        run_id = "run-" + uuid.uuid4().hex
        command = [
            _ml_python(),
            "-m",
            "pipeline.run_cli",
            "--request",
            str(request_path),
            "--input",
            str(input_path),
            "--output",
            str(output_path),
            "--run-id",
            run_id,
            "--limits",
            str(limits_path),
        ]
        process = OwnedProcess.start(command, cwd=str(_ml_dir()), env=_child_env())
        deadline = time.monotonic() + settings.RUN_V2_TIMEOUT_SECONDS
        while process.poll() is None:
            if time.monotonic() >= deadline:
                raise HTTPException(504, "Isolated analysis timed out")
            await asyncio.sleep(0.02)
        return_code = process.poll()
        if return_code == 2:
            raise HTTPException(422, "Input rejected by isolated protocol")
        if return_code != 0:
            raise HTTPException(502, "Isolated producer failed")
        try:
            with output_path.open("rb") as stream:
                payload = stream.read(settings.RUN_V2_MAX_BUNDLE_BYTES + 1)
            if len(payload) > settings.RUN_V2_MAX_BUNDLE_BYTES:
                raise ValueError("Output byte limit")
            bundle = parse_run_bundle(
                json.loads(payload),
                request=request,
                run_id=run_id,
                original_file_sha256=original_hash,
            )
            lineage = bundle.report.input_lineage
            if (
                lineage is None
                or lineage.effective_limits.max_source_points != limits["max_source_points"]
                or lineage.effective_limits.max_analysed_points != limits["max_analysed_points"]
                or bundle.snapshot.get("reader_limits") != limits
            ):
                raise ValueError("Effective budget binding mismatch")
            return bundle
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            raise HTTPException(502, "Isolated producer response was invalid") from exc
    except ProcessOwnershipError as exc:
        if process is None:
            cleanup_safe = getattr(exc, "cleanup_confirmed", True)
        raise HTTPException(503, "Owned process runtime is unavailable") from exc
    finally:
        if process is not None:
            cleanup_task = asyncio.create_task(asyncio.to_thread(process.stop_and_wait))
            try:
                while True:
                    try:
                        await asyncio.shield(cleanup_task)
                        break
                    except asyncio.CancelledError:
                        cancelled_during_cleanup = True
            except Exception as exc:
                cleanup_safe = False
                logger.error(
                    "Owned run cleanup failed; permit and scratch retained: %s", type(exc).__name__
                )
                raise HTTPException(503, "Owned process cleanup could not be confirmed") from exc
        if cleanup_safe:
            try:
                if stage is not None:
                    # Resolve immediately before recursive cleanup; never use a user path.
                    resolved = stage.resolve()
                    if resolved.parent != temporary_root or not resolved.name.startswith(
                        "treeq-run-"
                    ):
                        raise RuntimeError("Staging cleanup scope mismatch")
                    shutil.rmtree(resolved)
            finally:
                slots.release()
        if cancelled_during_cleanup:
            raise asyncio.CancelledError()
