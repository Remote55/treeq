"""Tiny source/transform/resource tests; not scanner accuracy evidence."""

import hashlib
from pathlib import Path

import numpy as np
import pytest
from treeq_contracts import RunRequest


def context(units="m"):
    return RunRequest.model_validate(
        {
            "schema_version": "treeq.run-request.v2",
            "protocol_version": "treeq.isolated-tree.v1",
            "request_id": "reader-fixture",
            "requested_quantities": ["observed_vertical_extent"],
            "input": {
                "mode": "isolated_tree",
                "format": "ply",
                "units": units,
                "axes": "xyz_z_up",
                "isolated_tree_declared": True,
                "acquisition": "unknown",
                "leaf_state": "unknown",
                "datum": {
                    "strategy": "explicit",
                    "source_z": -2 if units == "m" else -200,
                    "source_reference": "Synthetic datum",
                    "estimator": None,
                },
            },
        }
    )


def cloud(tmp_path: Path, rows: list[str], *, count=None, properties=None):
    props = properties or ["property double x", "property double y", "property double z"]
    data = (
        "\n".join(
            [
                "ply",
                "format ascii 1.0",
                f"element vertex {len(rows) if count is None else count}",
                *props,
                "end_header",
                *rows,
            ]
        )
        + "\n"
    )
    path = tmp_path / "input.ply"
    path.write_bytes(data.encode("ascii"))
    return path


def read(path, req=None, **kwargs):
    from pipeline.io.point_cloud import ReadLimits, read_point_cloud

    limits = kwargs.pop(
        "limits",
        ReadLimits(
            max_file_bytes=10000,
            max_header_bytes=1000,
            max_line_bytes=200,
            max_source_points=100,
            max_analysed_points=100,
        ),
    )
    return read_point_cloud(path, req or context(), limits=limits, seed=17, **kwargs)


def test_explicit_units_normalize_identical_geometry_without_moving_origin(tmp_path):
    metre = cloud(tmp_path, ["1 2 -2", "2 0 3"])
    a = read(metre)
    centimetre = cloud(tmp_path, ["100 200 -200", "200 0 300"])
    b = read(centimetre, context("cm"))
    np.testing.assert_array_equal(a.points, [[1, 2, -2], [2, 0, 3]])
    np.testing.assert_array_equal(a.points, b.points)
    assert a.lineage.normalized_xyz_sha256 == b.lineage.normalized_xyz_sha256
    assert a.lineage.original_file_sha256 != b.lineage.original_file_sha256
    assert a.declared_datum_m == b.declared_datum_m == -2
    assert a.lineage.transform_digest != b.lineage.transform_digest


def test_fractional_unit_geometry_uses_tolerance_not_hash_for_equivalence(tmp_path):
    metre = read(cloud(tmp_path, ["0.35 0 0"]))
    centimetre = read(cloud(tmp_path, ["35 0 0"]), context("cm"))
    np.testing.assert_allclose(metre.points, centimetre.points, rtol=1e-15, atol=0)
    # Hashes identify actual binary64 rows, not semantic geometry equivalence.
    assert metre.lineage.normalized_xyz_sha256 != centimetre.lineage.normalized_xyz_sha256


def test_hashes_are_original_bytes_and_little_endian_xyz_not_header_claims(tmp_path):
    path = cloud(tmp_path, ["-0 2 3", "4 5 6"])
    result = read(path)
    expected = np.array([[0, 2, 3], [4, 5, 6]], dtype="<f8").tobytes()
    assert result.lineage.original_file_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert result.lineage.normalized_xyz_sha256 == hashlib.sha256(expected).hexdigest()
    assert result.lineage.analysed_xyz_sha256 == hashlib.sha256(expected).hexdigest()
    assert result.lineage.source_points == result.lineage.parsed_points == 2
    assert result.lineage.sampling.method == "all"


def test_nonfinite_rows_are_counted_and_row_mapping_is_not_renumbered(tmp_path):
    path = cloud(tmp_path, ["0 0 0", "nan 0 1", "1 2 3", "1e999 0 0"])
    result = read(path)
    assert result.lineage.source_points == 4
    assert result.lineage.parsed_points == result.lineage.analysed_points == 2
    assert result.lineage.rejected_points == 2
    assert result.rejected_records == {"NONFINITE_XYZ": 2}
    np.testing.assert_array_equal(result.source_indices, [0, 2])


def test_sampling_is_deterministic_and_points_match_original_source_rows(tmp_path):
    from pipeline.io.point_cloud import ReadLimits

    path = cloud(tmp_path, [f"{i} 0 {i}" for i in range(50)])
    limits = ReadLimits(
        max_file_bytes=10000,
        max_header_bytes=1000,
        max_line_bytes=200,
        max_source_points=100,
        max_analysed_points=7,
    )
    first = read(path, limits=limits)
    second = read(path, limits=limits)
    assert first.lineage.analysed_points == 7
    assert first.lineage.parsed_points == 50
    assert first.lineage.sampling.method == "reservoir.v1"
    assert first.lineage.sampling.seed == 17
    np.testing.assert_array_equal(first.source_indices, second.source_indices)
    np.testing.assert_array_equal(first.points[:, 0], first.source_indices)
    assert np.all(np.diff(first.source_indices) > 0)
    assert (
        first.lineage.sampling.source_indices_sha256
        == hashlib.sha256(first.source_indices.astype("<u8").tobytes()).hexdigest()
    )
    assert first.lineage.analysed_xyz_sha256 == second.lineage.analysed_xyz_sha256


@pytest.mark.parametrize(
    "rows,count,code",
    [
        (["0 0 0"], 2, "RECORD_COUNT_MISMATCH"),
        (["0 0 0", "1 1 1"], 1, "RECORD_COUNT_MISMATCH"),
        (["0 0"], 1, "MALFORMED_RECORD"),
        (["not-a-number 0 0"], 1, "MALFORMED_RECORD"),
        (["nan inf 0"], 1, "NO_FINITE_POINTS"),
        ([], 100000000000, "SOURCE_POINT_LIMIT"),
    ],
)
def test_bad_records_and_exaggerated_headers_fail_with_public_codes(tmp_path, rows, count, code):
    from pipeline.io.point_cloud import PointCloudInputError

    with pytest.raises(PointCloudInputError) as caught:
        read(cloud(tmp_path, rows, count=count))
    assert caught.value.code == code
    assert str(tmp_path) not in str(caught.value)


def test_source_hash_mismatch_refuses_even_if_the_geometry_is_identical(tmp_path):
    from pipeline.io.point_cloud import PointCloudInputError

    path = cloud(tmp_path, ["1 2 3"])
    with pytest.raises(PointCloudInputError, match="INPUT_HASH_MISMATCH"):
        read(path, expected_file_sha256="f" * 64)


@pytest.mark.parametrize(
    "setting,value,code",
    [
        ("max_file_bytes", 10, "FILE_BYTE_LIMIT"),
        ("max_header_bytes", 30, "HEADER_BYTE_LIMIT"),
        ("max_line_bytes", 6, "LINE_BYTE_LIMIT"),
    ],
)
def test_byte_budgets_are_enforced_before_a_large_read(tmp_path, setting, value, code):
    from pipeline.io.point_cloud import PointCloudInputError, ReadLimits

    settings = {
        "max_file_bytes": 10000,
        "max_header_bytes": 1000,
        "max_line_bytes": 200,
        "max_source_points": 100,
        "max_analysed_points": 100,
    }
    settings[setting] = value
    with pytest.raises(PointCloudInputError, match=code):
        read(cloud(tmp_path, ["1 2 3"]), limits=ReadLimits(**settings))


def test_color_is_discarded_metadata_not_a_reference_label(tmp_path):
    path = cloud(
        tmp_path,
        ["1 2 3 255 0 0"],
        properties=[
            "property float x",
            "property float y",
            "property float z",
            "property uchar red",
            "property uchar green",
            "property uchar blue",
        ],
    )
    result = read(path)
    np.testing.assert_array_equal(result.points, [[1, 2, 3]])
    assert result.reference_labels is None
    assert result.discarded_properties == ("red", "green", "blue")


def test_reference_label_property_requires_a_separately_reviewed_layout(tmp_path):
    from pipeline.io.point_cloud import PointCloudInputError

    path = cloud(
        tmp_path,
        ["1 2 3 1"],
        properties=[
            "property float x",
            "property float y",
            "property float z",
            "property int label",
        ],
    )
    with pytest.raises(PointCloudInputError, match="UNSUPPORTED_LAYOUT"):
        read(path)


def test_python_only_numeric_spelling_is_not_valid_ply(tmp_path):
    from pipeline.io.point_cloud import PointCloudInputError

    with pytest.raises(PointCloudInputError, match="MALFORMED_RECORD"):
        read(cloud(tmp_path, ["1_0 2 3"]))


def test_source_row_hash_includes_gaps_from_nonfinite_vertices(tmp_path):
    path = cloud(tmp_path, ["1 2 3", "nan 0 0", "4 5 6"])
    result = read(path)
    expected = np.array([0, 2], dtype="<u8").tobytes()
    assert result.parsed_source_indices_sha256 == hashlib.sha256(expected).hexdigest()


def test_binary_ply_is_a_controlled_unsupported_format(tmp_path):
    from pipeline.io.point_cloud import PointCloudInputError

    path = cloud(tmp_path, ["1 2 3"])
    path.write_bytes(
        path.read_bytes().replace(b"format ascii 1.0", b"format binary_little_endian 1.0")
    )
    with pytest.raises(PointCloudInputError, match="UNSUPPORTED_FORMAT"):
        read(path)
