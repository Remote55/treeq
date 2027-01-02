"""Health check endpoints — for monitoring + load balancers."""

import asyncio
import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import copy_context
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException

from app.core.config import settings
from app.core.demo_security import compute_readiness_hmac
from app.services.pipeline_runner import (
    PipelineError,
    probe_pipeline_runtime,
    redact_operator_detail,
)

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness probe — returns immediately."""
    return {"status": "ok"}


# GET /health/ready was here, answering `SELECT 1` against a database this
# service no longer has. It would have reported "degraded" on a perfectly
# healthy deployment for the absence of something nothing uses — a readiness
# probe pointed at the wrong question. /health/pipeline below is the one that
# matters: it asks whether an analysis can actually run.


#: These are per-process probe policies, not a deployment-wide analysis quota.
#: Success stays cached for ten minutes; failure backs off for five seconds so
#: a broken runtime cannot start a subprocess for every public request.
_PIPELINE_PROBE_TTL_SECONDS = 600.0
_PIPELINE_PROBE_FAILURE_TTL_SECONDS = 5.0
_pipeline_probe: tuple[float, str] | None = None
_pipeline_probe_failure: float | None = None
_pipeline_probe_lock = threading.Lock()
_pipeline_probe_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="treeq-readiness")
_pipeline_probe_future: Future[str | None] | None = None


def _run_owned_pipeline_probe() -> str | None:
    """Publish an outcome only after the owned blocking probe finishes."""
    global _pipeline_probe, _pipeline_probe_failure

    try:
        version = probe_pipeline_runtime()
    except Exception as exc:
        detail = exc.operator_detail if isinstance(exc, PipelineError) else type(exc).__name__
        logger.error("pipeline readiness probe failed: %s", redact_operator_detail(detail))
        with _pipeline_probe_lock:
            _pipeline_probe = None
            _pipeline_probe_failure = time.monotonic()
        return None
    with _pipeline_probe_lock:
        _pipeline_probe = (time.monotonic(), version)
        _pipeline_probe_failure = None
    return version


async def _shared_pipeline_probe() -> tuple[str, bool]:
    """One blocking probe per API process, shared by both readiness routes.

    The concurrent Future belongs to the probe, not an HTTP caller. Cancelling
    a caller cannot cancel its queued/running worker or clear single-flight.
    """
    global _pipeline_probe_future

    with _pipeline_probe_lock:
        now = time.monotonic()
        if _pipeline_probe is not None and now - _pipeline_probe[0] < _PIPELINE_PROBE_TTL_SECONDS:
            return _pipeline_probe[1], True
        if (
            _pipeline_probe_failure is not None
            and now - _pipeline_probe_failure < _PIPELINE_PROBE_FAILURE_TTL_SECONDS
        ):
            raise PipelineError()
        if _pipeline_probe_future is None or _pipeline_probe_future.done():
            _pipeline_probe_future = _pipeline_probe_executor.submit(
                copy_context().run, _run_owned_pipeline_probe,
            )
        owned_future = _pipeline_probe_future

    version = await asyncio.shield(asyncio.wrap_future(owned_future))
    if version is None:
        raise PipelineError()
    return version, False


@router.get("/health/pipeline")
async def pipeline_readiness() -> dict[str, str]:
    """Can this deployment actually run an analysis?

    /health only says uvicorn answered. The image used to ship without the ML
    pipeline at all, so it passed /health while every analysis failed, and the
    only endpoint that checked otherwise - /health/demo-ready - is gated behind
    demo mode, which a public deployment turns off. That left the one question
    worth asking about a new deployment with no way to ask it.

    Unauthenticated on purpose: it reports a version string that already appears
    in the metadata of every analysis, and a readiness probe nobody can reach is
    not a readiness probe.
    """
    try:
        version, cached = await _shared_pipeline_probe()
    except PipelineError as exc:
        raise HTTPException(
            status_code=503,
            detail="ML pipeline is not reachable from this deployment",
        ) from exc

    return {"status": "ok", "pipeline_version": version, "cached": str(cached).lower()}


@router.get("/health/demo-ready")
async def demo_readiness(
    challenge: Annotated[str, Header(alias="X-TreeQ-Demo-Challenge")],
) -> dict[str, str]:
    """Prove that the authenticated demo caller reached a usable ML runtime."""
    if not settings.TREEQ_DEMO_MODE:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        pipeline_version, _cached = await _shared_pipeline_probe()
        challenge_hmac = compute_readiness_hmac(settings.TREEQ_DEMO_TOKEN, challenge)
    except PipelineError as exc:
        raise HTTPException(status_code=503, detail="Pipeline runtime unavailable") from exc
    except (UnicodeEncodeError, ValueError) as exc:
        logger.error("Invalid demo readiness configuration")
        raise HTTPException(status_code=503, detail="Demo readiness unavailable") from exc
    return {
        "status": "ready",
        "mode": "demo",
        "pipeline_version": pipeline_version,
        "challenge_hmac": challenge_hmac,
    }
