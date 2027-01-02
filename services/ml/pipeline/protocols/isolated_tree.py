"""Provisional isolated-tree geometry with declared context and a run snapshot.

No biological total height, biomass or accepted carbon is inferred. The caller
owns runtime capture and persistence of the returned snapshot and report.
"""

from __future__ import annotations

import hashlib
import math
import time
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
from treeq_contracts import RunReport, RunRequest, digest, parse_run_report
from treeq_contracts.report import Diagnostic, MethodRef, Quantity, Reason, RuntimeIdentity
from treeq_contracts.semantics import DEPENDENCIES, UNITS_POOLS

from pipeline.io.point_cloud import PointCloudInput
from pipeline.qsm import measure_dbh_candidate
from pipeline.single_tree import (
    GROUND_BIN_M,
    GROUND_MIN_POINTS,
    GROUND_MIN_SHARE,
    estimate_ground_datum,
)
from pipeline.wood_leaf_separation import segment_wood_leaf

MAX_NUMBER = 9007199254740991

# The estimator that runs. Requests can still only name lower-percentile.v1, which
# put the ground a median 0.42 m up the trunk on real isolated trees and so cut
# breast height too high; the snapshot records both names.
DATUM_ESTIMATOR = "lowest-populated-bin.v1"


class IsolatedProtocolError(ValueError):
    """Controlled producer error; it cannot be published as completed work."""


@dataclass(frozen=True)
class IsolatedTreeConfig:
    k_neighbors: int = 20
    linearity_min: float = 0.45
    planarity_max: float = 0.50
    verticality_boost_min: float = 0.55
    breast_height_m: float = 1.3
    slice_thickness_m: float = 0.3
    max_fitting_radius_m: float = 2.0
    fitting_iterations: int = 200
    inlier_tolerance_m: float = 0.02
    minimum_fit_quality: float = 0.8
    maximum_reported_dbh_cm: float = 120.0
    fitting_seed: int = 0

    def __post_init__(self) -> None:
        integers = (
            (self.k_neighbors, 3, 100),
            (self.fitting_iterations, 1, 10000),
            (self.fitting_seed, 0, MAX_NUMBER),
        )
        if any(
            isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi
            for v, lo, hi in integers
        ):
            raise ValueError("Invalid service-owned integer configuration")
        numbers = [
            v
            for k, v in asdict(self).items()
            if k not in {"k_neighbors", "fitting_iterations", "fitting_seed"}
        ]
        if any(
            isinstance(v, bool)
            or not isinstance(v, (int, float))
            or not math.isfinite(v)
            or abs(v) > MAX_NUMBER
            for v in numbers
        ):
            raise ValueError("Invalid finite configuration")
        ratios = (
            self.linearity_min,
            self.planarity_max,
            self.verticality_boost_min,
            self.minimum_fit_quality,
        )
        if any(not 0 <= v <= 1 for v in ratios):
            raise ValueError("Invalid ratio configuration")
        if self.breast_height_m != 1.3:
            raise ValueError("This protocol requires its declared height convention")
        if not (
            0 < self.slice_thickness_m <= 1
            and 0 < self.inlier_tolerance_m <= 1
            and 0 < self.maximum_reported_dbh_cm <= 400
            and max(0.01, self.maximum_reported_dbh_cm / 200) <= self.max_fitting_radius_m <= 10
        ):
            raise ValueError("Invalid fitting or reporting bounds")


@dataclass(frozen=True)
class IsolatedTreeResult:
    report: RunReport
    snapshot: dict[str, Any]
    labels: np.ndarray
    source_indices: np.ndarray


def _diagnostic(
    name: str, value: float | int | None, unit: str, reason: str = "NOT_AVAILABLE"
) -> Diagnostic:
    if value is not None and (not math.isfinite(value) or abs(value) > MAX_NUMBER):
        value = None
        reason = "NUMERIC_RANGE_UNSUPPORTED"
    return Diagnostic(
        name=name, value=value, unit=unit, missing_reason=reason if value is None else None
    )


def _validate_input(cloud: PointCloudInput, request: RunRequest) -> None:
    points, indices, lineage = cloud.points, cloud.source_indices, cloud.lineage
    if (
        points.shape != (lineage.analysed_points, 3)
        or points.dtype != np.dtype("float64")
        or len(points) == 0
        or not np.isfinite(points).all()
        or indices.shape != (len(points),)
        or indices.dtype != np.dtype("uint64")
        or np.any(indices >= lineage.source_points)
        or np.any(indices[1:] <= indices[:-1])
    ):
        raise IsolatedProtocolError("INPUT_LINEAGE_MISMATCH")
    if np.any(np.abs(points) > MAX_NUMBER):
        raise IsolatedProtocolError("NUMERIC_RANGE_UNSUPPORTED")
    xyz_hash = hashlib.sha256(np.asarray(points, dtype="<f8").tobytes()).hexdigest()
    if xyz_hash != lineage.analysed_xyz_sha256:
        raise IsolatedProtocolError("INPUT_LINEAGE_MISMATCH")
    indices_hash = hashlib.sha256(indices.astype("<u8").tobytes()).hexdigest()
    expected_indices_hash = (
        lineage.sampling.source_indices_sha256
        if lineage.sampling.method == "reservoir.v1"
        else cloud.parsed_source_indices_sha256
    )
    if indices_hash != expected_indices_hash:
        raise IsolatedProtocolError("INPUT_LINEAGE_MISMATCH")
    expected_datum = request.input.datum.source_z
    if expected_datum is not None:
        expected_datum *= 1 if request.input.units == "m" else 0.01
    if (
        lineage.transform.source_units != request.input.units
        or lineage.transform.axes != request.input.axes
        or expected_datum != cloud.declared_datum_m
    ):
        raise IsolatedProtocolError("INPUT_CONTEXT_MISMATCH")


def analyze_isolated_tree(
    cloud: PointCloudInput,
    request: RunRequest,
    *,
    run_id: str,
    runtime: RuntimeIdentity,
    config: IsolatedTreeConfig | None = None,
) -> IsolatedTreeResult:
    """Produce a validated provisional report; persist snapshot separately.

    No second sample, origin change, source-label inference or legacy adapter.
    Unknown runtime provenance is allowed with reasons, never invented here.
    """
    started = time.time_ns() // 1_000_000
    config = IsolatedTreeConfig() if config is None else config
    request = RunRequest.model_validate(request)
    runtime = RuntimeIdentity.model_validate(runtime)
    _validate_input(cloud, request)
    points = cloud.points
    segmentation_parameters = {
        "k_neighbors": config.k_neighbors,
        "linearity_min": config.linearity_min,
        "planarity_max": config.planarity_max,
        "verticality_boost_min": config.verticality_boost_min,
    }
    try:
        labels = segment_wood_leaf(points, **segmentation_parameters)
    except (ValueError, np.linalg.LinAlgError) as error:
        raise IsolatedProtocolError("SEGMENTATION_FAILED") from error
    if (
        not isinstance(labels, np.ndarray)
        or labels.shape != (len(points),)
        or not np.issubdtype(labels.dtype, np.integer)
        or not np.isin(labels, [0, 1]).all()
    ):
        raise IsolatedProtocolError("INVALID_SEGMENTATION")
    labels = labels.astype(np.int8, copy=True)
    z_min, z_max = float(points[:, 2].min()), float(points[:, 2].max())
    estimated = request.input.datum.strategy == "estimate"
    try:
        datum = estimate_ground_datum(points[:, 2]) if estimated else cloud.declared_datum_m
    except ValueError as error:
        raise IsolatedProtocolError("INVALID_DATUM") from error
    if datum is None or not math.isfinite(datum):
        raise IsolatedProtocolError("INVALID_DATUM")
    wood_positions = np.flatnonzero(labels == 0)
    candidate = measure_dbh_candidate(
        points[wood_positions],
        datum_m=datum,
        target_height_m=config.breast_height_m,
        slice_thickness_m=config.slice_thickness_m,
        max_radius_m=config.max_fitting_radius_m,
        n_iterations=config.fitting_iterations,
        inlier_tolerance_m=config.inlier_tolerance_m,
        seed=config.fitting_seed,
    )
    fitting_parameters = {
        "breast_height_m": config.breast_height_m,
        "slice_thickness_m": config.slice_thickness_m,
        "max_radius_m": config.max_fitting_radius_m,
        "n_iterations": config.fitting_iterations,
        "inlier_tolerance_m": config.inlier_tolerance_m,
        "seed": config.fitting_seed,
    }
    snapshot = {
        "schema_version": "treeq.isolated-snapshot.v1",
        "protocol": {
            "protocol_version": request.protocol_version,
            "producer_version": "isolated-geometry.v2",
            "criteria_reference": "repo:docs/ml/ISOLATED_TREE_PROTOCOL_V1.md",
            "segmentation": {
                "method": "tlsep-inspired-pca.v1",
                "parameters": segmentation_parameters,
                "randomness": "none",
                "label_convention": {"wood": 0, "leaf": 1},
            },
            "datum_estimator": {
                "method": DATUM_ESTIMATOR,
                "bin_m": GROUND_BIN_M,
                "min_share": GROUND_MIN_SHARE,
                "min_points": GROUND_MIN_POINTS,
                "basis": "retained_analysed_points",
            },
            "fitting": fitting_parameters,
            "reporting": {
                "minimum_fit_quality": config.minimum_fit_quality,
                "maximum_dbh_cm": config.maximum_reported_dbh_cm,
                "geometry_status_ceiling": "provisional",
                "total_height": "refused_without_capture_completeness",
                "biomass": "unsupported",
            },
        },
        "request_digest": digest(request.model_dump(mode="json")),
        "input_lineage": cloud.lineage.model_dump(mode="json"),
        "reader_limits": asdict(cloud.limits),
        "rejected_records": dict(cloud.rejected_records),
        "discarded_properties": list(cloud.discarded_properties),
        "parsed_source_indices_sha256": cloud.parsed_source_indices_sha256,
        "source_indices": cloud.source_indices.tolist(),
        "datum": {
            "strategy": request.input.datum.strategy,
            "datum_m": datum,
            "source_reference": request.input.datum.source_reference,
            "surveyed": False,
            "method": DATUM_ESTIMATOR if estimated else None,
            "requested_estimator": request.input.datum.estimator,
            "basis": "retained_analysed_points" if estimated else "source_declaration",
        },
        "segmentation": {
            "labels": labels.tolist(),
            "labels_sha256": hashlib.sha256(labels.tobytes()).hexdigest(),
            "wood_points": len(wood_positions),
            "leaf_points": int((labels == 1).sum()),
            "sparse_all_wood_fallback": len(points) < config.k_neighbors,
        },
        "dbh_slice_source_indices": cloud.source_indices[
            wood_positions[candidate.slice_indices]
        ].tolist(),
        "runtime": runtime.model_dump(mode="json"),
        "persisted": False,
    }
    snapshot_digest = digest(snapshot)
    sources = [f"sha256:{cloud.lineage.analysed_xyz_sha256}", f"snapshot:sha256:{snapshot_digest}"]
    datum_diagnostic = _diagnostic("datum_z_m", datum, "m")

    def quantity(
        name: str,
        value: float | None,
        status: str,
        reasons: list[str],
        diagnostics: list[Diagnostic],
        *,
        dependencies: list[str] | None = None,
    ) -> Quantity:
        unit, pool = UNITS_POOLS.get(name, ("kg CO2e", "aboveground_carbon"))
        return Quantity(
            quantity_id=name,
            name=name,
            value=value,
            unit=unit,
            pool=pool,
            status=status,
            reasons=[Reason(code=code, upstream_ids=[]) for code in reasons],
            dependencies=dependencies or [],
            method=MethodRef(method_id="isolated-geometry", version="2"),
            source_refs=sources,
            assumptions=["Declared isolated tree and source units are not independently verified."],
            diagnostics=diagnostics,
        )

    dbh_reason = candidate.reason
    if dbh_reason is None and candidate.dbh_cm is not None:
        if candidate.dbh_cm > config.maximum_reported_dbh_cm:
            dbh_reason = "DBH_OUTSIDE_REPORTING_POLICY"
        elif candidate.fit_quality is None or candidate.fit_quality < config.minimum_fit_quality:
            dbh_reason = "CIRCLE_FIT_QC_REFUSED"
        elif len(points) < config.k_neighbors:
            dbh_reason = "SEGMENTATION_TOO_SPARSE"
    dbh = quantity(
        "dbh",
        None if dbh_reason else candidate.dbh_cm,
        "refused" if dbh_reason else "provisional",
        [dbh_reason]
        if dbh_reason
        else [
            "ESTIMATED_DATUM" if estimated else "DECLARED_DATUM_UNVERIFIED",
            "STEM_CONVENTION_UNVERIFIED",
        ],
        [
            datum_diagnostic,
            _diagnostic(
                "candidate_dbh_cm", candidate.dbh_cm, "cm", candidate.reason or "NOT_AVAILABLE"
            ),
            _diagnostic("circle_fit_quality", candidate.fit_quality, "ratio"),
            _diagnostic("slice_support_points", len(candidate.slice_indices), "count"),
            _diagnostic("circle_residual_median_m", candidate.residual_median_m, "m"),
            _diagnostic(
                "circle_center_x_m",
                candidate.center_xy_m[0] if candidate.center_xy_m else None,
                "m",
            ),
            _diagnostic(
                "circle_center_y_m",
                candidate.center_xy_m[1] if candidate.center_xy_m else None,
                "m",
            ),
        ],
    )
    extent = z_max - z_min
    valid_extent = math.isfinite(extent) and extent <= MAX_NUMBER
    values = {
        "dbh": dbh,
        "total_height": quantity(
            "total_height",
            None,
            "refused",
            ["TOP_COMPLETENESS_UNVERIFIED"],
            [datum_diagnostic, _diagnostic("highest_observed_above_datum_m", z_max - datum, "m")],
        ),
        "observed_vertical_extent": quantity(
            "observed_vertical_extent",
            extent if valid_extent else None,
            "provisional" if valid_extent else "refused",
            ["ANALYSED_POINTS_ONLY"] if valid_extent else ["NUMERIC_RANGE_UNSUPPORTED"],
            [
                _diagnostic("analysed_min_z_m", z_min, "m"),
                _diagnostic("analysed_max_z_m", z_max, "m"),
            ],
        ),
    }
    required = set(request.requested_quantities)
    dependency_names = dict(DEPENDENCIES, co2eq_stock={"aboveground_carbon"})

    def add_dependencies(name: str) -> None:
        for dep in sorted(dependency_names.get(name, set())):
            if dep not in required:
                required.add(dep)
                add_dependencies(dep)

    for name in list(required):
        add_dependencies(name)

    def add_quantity(name: str) -> None:
        if name in values:
            return
        deps = sorted(dependency_names.get(name, set()))
        for dep in deps:
            add_quantity(dep)
        q = quantity(
            name,
            None,
            "unsupported",
            ["BIOMASS_POLICY_NOT_IMPLEMENTED"]
            if name != "wood_density"
            else ["DENSITY_SOURCE_NOT_PROVIDED"],
            [],
            dependencies=deps,
        )
        unavailable = [dep for dep in deps if values[dep].status in {"unsupported", "refused"}]
        if unavailable:
            q.reasons.append(Reason(code="DEPENDENCY_UNAVAILABLE", upstream_ids=unavailable))
        values[name] = q

    for name in sorted(required):
        add_quantity(name)
    report = RunReport(
        schema_version="treeq.run-report.v2",
        original_file_sha256=cloud.lineage.original_file_sha256,
        run_id=run_id,
        parent_run_id=None,
        request=request,
        request_digest=snapshot["request_digest"],
        protocol_digest=digest(snapshot["protocol"]),
        runtime=runtime,
        registries=[],
        started_at_unix_ms=started,
        finished_at_unix_ms=time.time_ns() // 1_000_000,
        execution="completed",
        execution_reason=None,
        completeness="refused",
        input_lineage=cloud.lineage,
        input_reason=None,
        quantities=[values[name] for name in sorted(required)],
        aggregates=[],
        limitations=[
            "PROVISIONAL_GEOMETRY_PROTOCOL",
            "ANALYSED_POINTS_ONLY",
            "TOP_COMPLETENESS_UNVERIFIED",
            "BIOMASS_POLICY_NOT_IMPLEMENTED",
            "SNAPSHOT_NOT_PERSISTED",
        ],
    )
    report = parse_run_report(
        report, request=request, original_file_sha256=cloud.lineage.original_file_sha256
    )
    labels.setflags(write=False)
    return IsolatedTreeResult(report, snapshot, labels, cloud.source_indices)
