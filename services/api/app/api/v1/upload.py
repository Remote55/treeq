"""Point-cloud upload and synchronous analysis.

Input is a point cloud from a scanner. A photogrammetry path was sketched here
and has been dropped: whether photographs of a real trunk yield enough points to
fit a circle at breast height was never established, so it promised a capability
nobody had shown was reachable.

Analysis is synchronous and finishes inside the request: the pipeline measured a
16-tree plot of 447,089 points in 10 seconds and this route caps an analysis at
200,000. An async queue existed alongside it and was removed — nothing called
it, no deployment started its worker, and it answered 202 "queued" for work that
could not run.

TODO:
- LAS/LAZ direct upload to Supabase Storage (chunked via tus protocol)
"""

import logging
import tempfile
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.schemas.analyze import AnalyzeResponse, InputMode
from app.services import analysis_slots, segmented_cloud_store, species_catalogue
from app.services.legacy_assessment import build_legacy_assessment
from app.services.pipeline_runner import PipelineError, redact_operator_detail, run_pipeline
from app.services.upload_validation import read_upload_limited, validate_upload

router = APIRouter()
logger = logging.getLogger(__name__)


def _run_pipeline_on_bytes(
    data: bytes, ext: str, species: str | None = None, input_mode: InputMode = "plot"
) -> dict[str, Any]:
    """Persist bytes to a temp file, run the pipeline, clean up. Blocking — run
    in a threadpool from async endpoints.

    Also asks the pipeline for the segmented cloud and registers it, so the
    viewer can show the wood/leaf separation these numbers came from instead of
    continuing to display the raw upload.
    """
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
        tf.write(data)
        tmp_path = Path(tf.name)
    cloud_id, cloud_path = segmented_cloud_store.store.reserve()
    try:
        raw_result = run_pipeline(
            tmp_path, input_mode=input_mode, segmented_ply_out=cloud_path, species=species
        )
        if isinstance(raw_result, dict):
            # Reporting policy is derived here, never delegated to the producer.
            raw_result = {key: value for key, value in raw_result.items() if key != "assessment"}
        try:
            result = AnalyzeResponse.model_validate(raw_result)
            result.assessment = build_legacy_assessment(result)
        except ValidationError as exc:
            # Invalid producer data is a gateway failure, not input validation.
            # Do not publish its artifact or expose raw values/operator paths.
            raise PipelineError(
                public_message="Analysis response was invalid.",
                operator_detail=f"Analysis contract rejected {exc.error_count()} violation(s)",
            ) from exc
        # commit returns None when the pipeline wrote nothing, and the response
        # then carries no id. A missing picture is reported as missing.
        result.segmented_cloud_id = segmented_cloud_store.store.commit(cloud_id, cloud_path)
        return result.model_dump()
    except Exception:
        cloud_path.unlink(missing_ok=True)
        raise
    finally:
        tmp_path.unlink(missing_ok=True)


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_point_cloud(
    file: UploadFile = File(...),
    species: str | None = Form(
        default=None,
        description=(
            "Scientific name, if known. Selects the catalogue density estimate; "
            "this is not density measured from the uploaded tree or a guaranteed error reduction."
        ),
    ),
    input_mode: InputMode = Form(
        default="plot",
        description=(
            "What the file holds: 'plot' for several trees with ground around them, "
            "'single_tree' for one tree cropped on its own. Never guessed from the points: one "
            "tree sent as 'plot' is measured less accurately or not at all, and a plot sent as "
            "'single_tree' can come back as one plausible tree."
        ),
    ),
) -> AnalyzeResponse:
    """Upload a point-cloud file, run the full pipeline, return carbon results.

    Runs the pipeline and returns the full result. Concurrency is capped by
    MAX_CONCURRENT_ANALYSES; a caller arriving when every slot is busy gets 503.
    """
    # The same cap the middleware already held the request body to, checked again
    # on the file itself. Demo mode may lower it; it may not raise it.
    data = await read_upload_limited(file, settings.ANALYZE_UPLOAD_CAP_BYTES)
    ext = validate_upload(file.filename, data)

    # A name the catalogue does not know is refused rather than ignored. Falling
    # back to the default density would answer with a number that looks like it
    # used the species the caller asked for, and be 40% out without saying so.
    chosen = (species or "").strip() or None
    if chosen is not None and not species_catalogue.is_known(chosen):
        raise HTTPException(
            status_code=422,
            detail=f"Unknown species '{chosen}'. See GET /api/v1/upload/species.",
        )

    # Taken before the work and released after it. run_in_threadpool's pool is
    # 40 threads wide, so without this an unauthenticated route could hold forty
    # pipeline subprocesses at once, each with its own interpreter and cloud.
    # Refused rather than queued: the caller learns now instead of waiting
    # behind a multi-minute subprocess for something else to time out.
    admitted_slots = analysis_slots.slots
    if not admitted_slots.try_acquire():
        logger.warning("analysis refused: all %d slots busy", admitted_slots.limit)
        raise HTTPException(
            status_code=503,
            detail="Server is analysing other uploads. Try again shortly.",
            headers={"Retry-After": "30"},
        )
    ownership_lock = threading.Lock()
    worker_started = False
    dispatch_cancelled = False

    def run_admitted_analysis() -> dict[str, Any]:
        nonlocal worker_started
        with ownership_lock:
            # Cancellation can race with dispatch after the thread pool has
            # dequeued this callable. A released pending permit must not start
            # work later, even if the callable still reaches a worker thread.
            if dispatch_cancelled:
                raise PipelineError(operator_detail="Analysis cancelled before worker start")
            worker_started = True
        try:
            return _run_pipeline_on_bytes(data, ext, chosen, input_mode)
        finally:
            # Native asyncio cancellation does not stop a running thread or
            # its subprocess. The worker retains its permit through pipeline
            # completion/timeout and temporary-file cleanup.
            admitted_slots.release()

    try:
        result = await run_in_threadpool(run_admitted_analysis)
    except PipelineError as exc:
        logger.error("Pipeline execution failed: %s", redact_operator_detail(exc.operator_detail))
        raise HTTPException(status_code=502, detail=exc.public_message) from exc
    finally:
        with ownership_lock:
            if not worker_started:
                dispatch_cancelled = True
                admitted_slots.release()

    return AnalyzeResponse(**result)


@router.get("/segmented/{cloud_id}")
async def download_segmented_cloud(cloud_id: str) -> Response:
    """Return the segmented PLY an analysis produced.

    404 covers unknown, expired and malformed ids alike: the caller has no
    business learning which of the three it was, and the store treats anything
    that is not id-shaped as unknown rather than touching the filesystem.
    """
    data = segmented_cloud_store.store.get(cloud_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Segmented cloud not found or expired")

    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={
            # The bytes never change under an id, but they do stop existing, so
            # let a client cache within the lifetime and not beyond it.
            "cache-control": "private, max-age=600",
            "content-disposition": 'attachment; filename="segmented.ply"',
        },
    )


@router.post("/las", status_code=501)
async def upload_las() -> dict[str, str]:
    """Direct .las/.laz upload to Supabase Storage. TODO Phase 1."""
    return {"message": "Not implemented — see TODO in upload.py"}


# There was a POST /photos here, returning 501 with "TODO: implement", for a
# photogrammetry path that has been dropped. Whether photogrammetry of a real
# trunk even yields enough points to fit a circle at breast height was never
# established, so the endpoint advertised a capability nobody had shown was
# reachable. This service takes point clouds from a scanner.


@router.get("/species")
async def list_species() -> dict[str, object]:
    """Return catalogue density estimates and their recorded verification flags.

    The per-row flags distinguish equation verification from density-source
    verification. A cited catalogue density is not a measurement from this tree
    and does not establish its suitability for every site or growth form.
    Unspecified species uses the pipeline's configured density assumption.
    """
    catalogue = species_catalogue.load_species()
    return {
        "species": [
            {
                "name_sci": item.name_sci,
                "name_th": item.name_th,
                "name_en": item.name_en,
                "wood_density_kg_m3": item.wood_density,
                "coefficients_verified": item.coefficients_verified,
                "density_verified": item.density_verified,
            }
            for item in sorted(catalogue.values(), key=lambda s: s.name_sci)
        ],
        "note": (
            "Catalogue densities are estimates, not measurements of the uploaded tree. "
            "Read each source-verification flag; unspecified species uses a density assumption."
        ),
    }
