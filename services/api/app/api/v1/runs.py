"""Opt-in token-protected demo endpoint; no public artifact retrieval."""

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import ValidationError
from treeq_contracts import RunRequest
from treeq_contracts.bundle import RunBundle

from app.core.config import settings
from app.services.run_v2 import run_uploaded_isolated

router = APIRouter()


@router.post("/analyze", response_model=RunBundle)
async def analyze_run(file: UploadFile = File(...), request_json: str = Form(...)) -> RunBundle:
    if not settings.TREEQ_RUN_V2_ENABLED or not settings.TREEQ_DEMO_MODE:
        raise HTTPException(404, "Not found")
    if len(request_json.encode("utf-8")) > 16384:
        raise HTTPException(422, "Request context too large")
    try:
        request = RunRequest.model_validate_json(request_json)
    except ValidationError as exc:
        raise HTTPException(422, "Invalid isolated request context") from exc
    return await run_uploaded_isolated(file, request)
