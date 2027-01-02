"""Bound report/snapshot transport; integrity is not scientific validation."""

import hashlib
import struct
from itertools import pairwise
from typing import Any, Literal, Self

from pydantic import model_validator

from .binding import parse_run_report
from .canonical import digest
from .report import RunReport
from .request import RunRequest
from .scalars import ContractModel


class RunBundle(ContractModel):
    schema_version: Literal["treeq.run-bundle.v1"]
    report: RunReport
    snapshot: dict[str, Any]
    runtime_manifest: dict[str, Any]

    @model_validator(mode="after")
    def validate_bindings(self) -> Self:
        report, snapshot = self.report, self.snapshot
        lineage = report.input_lineage
        if lineage is None or snapshot.get("schema_version") != "treeq.isolated-snapshot.v1":
            raise ValueError("Bundle requires isolated snapshot and lineage")
        if (
            snapshot.get("request_digest") != report.request_digest
            or snapshot.get("input_lineage") != lineage.model_dump(mode="json")
            or snapshot.get("runtime") != report.runtime.model_dump(mode="json")
            or digest(snapshot.get("protocol")) != report.protocol_digest
        ):
            raise ValueError("Snapshot/report binding mismatch")
        snapshot_ref = f"snapshot:sha256:{digest(snapshot)}"
        xyz_ref = f"sha256:{lineage.analysed_xyz_sha256}"
        if any(snapshot_ref not in q.source_refs or xyz_ref not in q.source_refs for q in report.quantities):
            raise ValueError("Snapshot source reference mismatch")
        labels = snapshot.get("segmentation", {}).get("labels")
        indices = snapshot.get("source_indices")
        if (
            not isinstance(labels, list)
            or len(labels) != lineage.analysed_points
            or any(type(v) is not int or v not in (0, 1) for v in labels)
            or not isinstance(indices, list)
            or len(indices) != len(labels)
            or any(type(v) is not int or not 0 <= v < lineage.source_points for v in indices)
            or any(a >= b for a, b in pairwise(indices))
        ):
            raise ValueError("Invalid snapshot labels/mapping")
        segmentation = snapshot["segmentation"]
        if (
            segmentation.get("labels_sha256") != hashlib.sha256(bytes(labels)).hexdigest()
            or segmentation.get("wood_points") != labels.count(0)
            or segmentation.get("leaf_points") != labels.count(1)
        ):
            raise ValueError("Segmentation identity mismatch")
        indices_hash = hashlib.sha256(b"".join(struct.pack("<Q", i) for i in indices)).hexdigest()
        expected = (
            lineage.sampling.source_indices_sha256
            if lineage.sampling.method == "reservoir.v1"
            else snapshot.get("parsed_source_indices_sha256")
        )
        if indices_hash != expected:
            raise ValueError("Source mapping identity mismatch")
        manifest = self.runtime_manifest
        if (
            manifest.get("identity") != report.runtime.model_dump(mode="json")
            or digest(manifest.get("source")) != report.runtime.source_digest
            or digest(manifest.get("environment")) != report.runtime.environment_digest
        ):
            raise ValueError("Runtime manifest mismatch")
        return self


def parse_run_bundle(
    value: object, *, request: RunRequest, run_id: str, original_file_sha256: str | None = None
) -> RunBundle:
    bundle = RunBundle.model_validate(value)
    parse_run_report(
        bundle.report, request=request,
        original_file_sha256=original_file_sha256 or bundle.report.original_file_sha256,
    )
    if bundle.report.run_id != run_id:
        raise ValueError("Run identity mismatch")
    return bundle
