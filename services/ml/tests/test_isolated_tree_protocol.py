"""Analytic geometry and reporting behavior, not empirical tree accuracy."""

import hashlib
from dataclasses import replace

import numpy as np
import pytest
from treeq_contracts import RunRequest, parse_run_report
from treeq_contracts.report import RuntimeIdentity

from pipeline.io.point_cloud import ReadLimits, read_point_cloud


def request(*, units="m", datum=0.0, estimate=False, quantities=None):
    return RunRequest.model_validate(
        {
            "schema_version": "treeq.run-request.v2",
            "protocol_version": "treeq.isolated-tree.v1",
            "request_id": "analytic-protocol-test",
            "requested_quantities": quantities
            or ["dbh", "total_height", "observed_vertical_extent"],
            "input": {
                "mode": "isolated_tree",
                "format": "ply",
                "units": units,
                "axes": "xyz_z_up",
                "isolated_tree_declared": True,
                "acquisition": "unknown",
                "leaf_state": "unknown",
                "datum": {
                    "strategy": "estimate" if estimate else "explicit",
                    "source_z": None if estimate else datum,
                    "source_reference": None if estimate else "Synthetic declaration",
                    "estimator": "lower-percentile.v1" if estimate else None,
                },
            },
        }
    )


def cloud(tmp_path, points, req, *, cap=1000):
    path = tmp_path / "analytic.ply"
    records = [" ".join(format(float(v), ".17g") for v in row) for row in points]
    path.write_text(
        "\n".join(
            [
                "ply",
                "format ascii 1.0",
                f"element vertex {len(records)}",
                "property double x",
                "property double y",
                "property double z",
                "end_header",
                *records,
            ]
        )
        + "\n",
        encoding="ascii",
    )
    return read_point_cloud(
        path,
        req,
        limits=ReadLimits(
            max_file_bytes=100000,
            max_header_bytes=1000,
            max_line_bytes=200,
            max_source_points=1000,
            max_analysed_points=cap,
        ),
        seed=17,
    )


def ring(radius=0.15, z=1.3):
    angles = np.linspace(0, 2 * np.pi, 64, endpoint=False)
    return np.column_stack((radius * np.cos(angles), radius * np.sin(angles), np.full(64, z)))


def runtime():
    return RuntimeIdentity(
        code_revision=None,
        code_reason="NOT_CAPTURED",
        code_dirty=None,
        dirty_reason="NOT_CAPTURED",
        source_digest=None,
        source_reason="NOT_ARCHIVED",
        environment_digest=None,
        environment_reason="NOT_ARCHIVED",
        platform="synthetic-software-test",
    )


def analyze(points, req, monkeypatch=None, **kwargs):
    from pipeline.protocols import isolated_tree

    if monkeypatch is not None:
        monkeypatch.setattr(
            isolated_tree, "segment_wood_leaf", lambda p, **_: np.zeros(len(p), dtype=np.int8)
        )
    return isolated_tree.analyze_isolated_tree(
        points, req, run_id="analytic-run", runtime=runtime(), **kwargs
    )


def by_name(result, name):
    return next(q for q in result.report.quantities if q.name == name)


def test_raw_candidate_keeps_large_diameter_and_historical_wrapper_keeps_its_bounds():
    from pipeline.qsm import measure_dbh, measure_dbh_candidate

    candidate = measure_dbh_candidate(ring(0.8), datum_m=0)
    assert candidate.dbh_cm == pytest.approx(160, abs=1e-8)
    assert candidate.fit_quality == 1
    assert candidate.slice_indices.size == 64
    assert measure_dbh(ring(0.8)) == (0, 0)
    assert measure_dbh(ring())[0] == pytest.approx(30, abs=1e-8)


def test_translation_with_explicit_datum_preserves_dbh(tmp_path, monkeypatch):
    original = np.vstack((ring(), [[0, 0, 0], [0, 0, 10]]))
    req = request()
    a = analyze(cloud(tmp_path, original, req), req, monkeypatch)
    moved = original + np.array([100, -50, -2])
    moved_req = request(datum=-2)
    b = analyze(cloud(tmp_path, moved, moved_req), moved_req, monkeypatch)
    assert by_name(a, "dbh").value == pytest.approx(30, abs=1e-8)
    assert by_name(b, "dbh").value == pytest.approx(30, abs=1e-8)
    assert by_name(b, "dbh").status == "provisional"
    assert b.report.completeness == "refused"
    assert b.snapshot["datum"]["datum_m"] == -2


def test_dbh_refusal_does_not_remove_observed_extent(tmp_path, monkeypatch):
    req = request()
    result = analyze(cloud(tmp_path, [[0, 0, 0], [0, 0, 4]], req), req, monkeypatch)
    assert by_name(result, "dbh").value is None
    assert by_name(result, "dbh").status == "refused"
    assert by_name(result, "observed_vertical_extent").value == 4
    assert by_name(result, "total_height").value is None


def test_wood_mask_top_never_becomes_total_tree_height(tmp_path, monkeypatch):
    from pipeline.protocols import isolated_tree

    req = request()
    points = cloud(tmp_path, np.vstack((ring(), [[0, 0, 0], [0, 0, 10]])), req)
    labels = np.zeros(len(points.points), dtype=np.int8)
    labels[-1] = 1
    monkeypatch.setattr(isolated_tree, "segment_wood_leaf", lambda *_args, **_kwargs: labels)
    result = analyze(points, req)
    assert by_name(result, "total_height").status == "refused"
    assert by_name(result, "total_height").value is None
    assert by_name(result, "observed_vertical_extent").value == 10
    assert by_name(result, "dbh").value == pytest.approx(30, abs=1e-8)


def test_estimated_datum_is_recorded_as_percentile_not_surveyed(tmp_path, monkeypatch):
    req = request(estimate=True, quantities=["observed_vertical_extent"])
    result = analyze(cloud(tmp_path, [[0, 0, 10], [0, 0, 20]], req), req, monkeypatch)
    assert result.snapshot["datum"]["datum_m"] == pytest.approx(10.1)
    assert result.snapshot["datum"]["strategy"] == "estimate"
    assert result.snapshot["datum"]["surveyed"] is False
    assert result.snapshot["datum"]["percentile"] == 1
    assert result.snapshot["datum"]["interpolation"] == "linear"


def test_large_diameter_is_refused_with_unclipped_diagnostic(tmp_path, monkeypatch):
    req = request()
    result = analyze(cloud(tmp_path, ring(0.8), req), req, monkeypatch)
    dbh = by_name(result, "dbh")
    assert dbh.status == "refused" and dbh.value is None
    assert any(r.code == "DBH_OUTSIDE_REPORTING_POLICY" for r in dbh.reasons)
    raw = next(d for d in dbh.diagnostics if d.name == "candidate_dbh_cm")
    assert raw.value == pytest.approx(160, abs=1e-8)


def test_real_segmentation_and_sampling_mapping_are_preserved(tmp_path):
    req = request(quantities=["observed_vertical_extent"])
    points = cloud(tmp_path, [[0, 0, i] for i in range(30)], req, cap=7)
    result = analyze(points, req)
    np.testing.assert_array_equal(result.source_indices, points.source_indices)
    assert result.report.input_lineage == points.lineage
    assert len(result.labels) == 7 and set(result.labels) <= {0, 1}
    assert result.snapshot["source_indices"] == points.source_indices.tolist()
    assert result.snapshot["reader_limits"]["max_file_bytes"] == 100000
    assert result.snapshot["reader_limits"]["max_analysed_points"] == 7
    assert (
        result.snapshot["segmentation"]["labels_sha256"]
        == hashlib.sha256(result.labels.tobytes()).hexdigest()
    )
    expected_extent = points.points[:, 2].max() - points.points[:, 2].min()
    assert by_name(result, "observed_vertical_extent").value == expected_extent
    assert "ANALYSED_POINTS_ONLY" in result.report.limitations


def test_segmentation_called_once_and_empty_wood_is_quantity_refusal(tmp_path, monkeypatch):
    from pipeline.protocols import isolated_tree

    req = request()
    points = cloud(tmp_path, ring(), req)
    calls = []

    def leaf_only(p, **parameters):
        calls.append(parameters)
        return np.ones(len(p), dtype=np.int8)

    monkeypatch.setattr(isolated_tree, "segment_wood_leaf", leaf_only)
    result = analyze(points, req)
    assert len(calls) == 1
    assert calls[0] == result.snapshot["protocol"]["segmentation"]["parameters"]
    assert by_name(result, "dbh").value is None
    assert by_name(result, "observed_vertical_extent").value == 0


def test_requested_carbon_is_unsupported_with_real_dependency_graph(tmp_path, monkeypatch):
    req = request(quantities=["co2eq_stock", "bgb", "total_biomass_carbon"])
    result = analyze(cloud(tmp_path, ring(), req), req, monkeypatch)
    parsed = parse_run_report(
        result.report.model_dump(mode="json"),
        request=req,
        original_file_sha256=result.report.original_file_sha256,
    )
    assert parsed == result.report
    assert not parsed.aggregates and parsed.completeness == "refused"
    for name in ["co2eq_stock", "agb", "bgb", "aboveground_carbon", "total_biomass_carbon"]:
        q = by_name(result, name)
        assert q.value is None and q.status == "unsupported"
        assert any(r.code == "DEPENDENCY_UNAVAILABLE" for r in q.reasons)


@pytest.mark.parametrize(
    "invalid", [np.zeros(2, dtype=np.int8), np.full(64, 2, dtype=np.int8), np.ones(64, dtype=bool)]
)
def test_invalid_segmentation_cannot_publish_a_completed_report(tmp_path, monkeypatch, invalid):
    from pipeline.protocols import isolated_tree

    req = request()
    points = cloud(tmp_path, ring(), req)
    monkeypatch.setattr(isolated_tree, "segment_wood_leaf", lambda *_a, **_k: invalid)
    with pytest.raises(isolated_tree.IsolatedProtocolError, match="INVALID_SEGMENTATION"):
        analyze(points, req)


def test_tampered_analysed_points_cannot_reuse_old_lineage(tmp_path):
    from pipeline.protocols.isolated_tree import IsolatedProtocolError

    req = request()
    points = cloud(tmp_path, ring(), req)
    changed = points.points.copy()
    changed[0, 0] += 1
    with pytest.raises(IsolatedProtocolError, match="INPUT_LINEAGE_MISMATCH"):
        analyze(replace(points, points=changed), req)


def test_downcast_measurement_array_is_refused_even_when_integer_coordinates_hash_identically(
    tmp_path,
):
    from pipeline.protocols.isolated_tree import IsolatedProtocolError

    req = request(quantities=["observed_vertical_extent"])
    points = cloud(tmp_path, [[0, 0, 0], [0, 0, 4]], req)
    with pytest.raises(IsolatedProtocolError, match="INPUT_LINEAGE_MISMATCH"):
        analyze(replace(points, points=points.points.astype(np.float32)), req)


def test_extreme_coordinate_range_is_a_controlled_error(tmp_path):
    from pipeline.protocols.isolated_tree import IsolatedProtocolError

    req = request(estimate=True, quantities=["observed_vertical_extent"])
    points = cloud(tmp_path, [[0, 0, 1e20], [0, 0, 1e20]], req)
    with pytest.raises(IsolatedProtocolError, match="NUMERIC_RANGE_UNSUPPORTED"):
        analyze(points, req)


def test_service_configuration_rejects_radius_below_candidate_fitting_support():
    from pipeline.protocols.isolated_tree import IsolatedTreeConfig

    with pytest.raises(ValueError, match="Invalid fitting or reporting bounds"):
        IsolatedTreeConfig(maximum_reported_dbh_cm=0.5, max_fitting_radius_m=0.005)


def test_all_points_mapping_cannot_reassign_a_rejected_source_row(tmp_path):
    from pipeline.protocols.isolated_tree import IsolatedProtocolError

    req = request(quantities=["observed_vertical_extent"])
    points = cloud(tmp_path, [[0, 0, 0], [float("nan"), 0, 1], [0, 0, 4]], req)
    indices = np.array([1, 2], dtype=np.uint64)
    with pytest.raises(IsolatedProtocolError, match="INPUT_LINEAGE_MISMATCH"):
        analyze(replace(points, source_indices=indices), req)
