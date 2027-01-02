"""Validate reports against the request and uploaded bytes held by a consumer."""

from .canonical import digest
from .report import RunReport
from .request import RunRequest


def parse_run_report(
    payload: object, *, request: RunRequest, original_file_sha256: str
) -> RunReport:
    report = RunReport.model_validate(payload)
    if (
        report.request.request_id != request.request_id
        or report.request_digest != digest(request.model_dump(mode="json"))
        or report.original_file_sha256 != original_file_sha256
    ):
        raise ValueError("Run report binding mismatch")
    return report
