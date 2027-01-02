"""Tiny source/transform/resource tests; not scanner accuracy evidence."""

import hashlib
import json
import random
import struct
import tracemalloc
import warnings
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


def test_python_only_numeric_spelling_is_not_valid_ply(tmp_path):
    from pipeline.io.point_cloud import PointCloudInputError

    with pytest.raises(PointCloudInputError, match="MALFORMED_RECORD"):
        read(cloud(tmp_path, ["1_0 2 3"]))


def test_source_row_hash_includes_gaps_from_nonfinite_vertices(tmp_path):
    path = cloud(tmp_path, ["1 2 3", "nan 0 0", "4 5 6"])
    result = read(path)
    expected = np.array([0, 2], dtype="<u8").tobytes()
    assert result.parsed_source_indices_sha256 == hashlib.sha256(expected).hexdigest()


# --- Files real tools write -------------------------------------------------

REPO = Path(__file__).resolve().parents[3]
XYZ = (("x", "double"), ("y", "double"), ("z", "double"))
#: Every scalar type name PLY defines, with its NumPy code.
TYPES = {
    "char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1",
    "short": "i2", "int16": "i2", "ushort": "u2", "uint16": "u2",
    "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4",
    "float": "f4", "float32": "f4", "double": "f8", "float64": "f8",
}  # fmt: skip
ORDERS = {"binary_little_endian": "<", "binary_big_endian": ">"}


def limits(**changes):
    from pipeline.io.point_cloud import ReadLimits

    return ReadLimits(
        **{
            "max_file_bytes": 50_000_000,
            "max_header_bytes": 65536,
            "max_line_bytes": 4096,
            "max_source_points": 2_000_000,
            "max_analysed_points": 1_000_000,
            **changes,
        }
    )


def write_ply(
    path, columns, rows, *, encoding="ascii", before=(), after=(), tail=b"", count=None, eol="\n"
):
    """One small writer for both encodings, so a pair of files differs in nothing else."""
    lines = ["ply", f"format {encoding} 1.0", *before]
    lines.append(f"element vertex {len(rows) if count is None else count}")
    lines += [f"property {kind} {name}" for name, kind in columns]
    lines += [*after, "end_header"]
    if encoding == "ascii":
        body = "".join(" ".join(repr(v) for v in row) + "\n" for row in rows).encode("ascii")
    else:
        dtype = np.dtype([(name, ORDERS[encoding] + TYPES[kind]) for name, kind in columns])
        body = np.array([tuple(row) for row in rows], dtype=dtype).tobytes()
    path.write_bytes((eol.join(lines) + eol).encode("ascii") + body + tail)
    return path


def refusal(path, **kwargs):
    from pipeline.io.point_cloud import PointCloudInputError

    with pytest.raises(PointCloudInputError) as caught:
        read(path, limits=kwargs.pop("limits", limits()), **kwargs)
    return caught.value.code


def identity(result):
    """Everything that must not depend on how the same rows were encoded."""
    lineage = result.lineage.model_dump(mode="json")
    del lineage["original_file_sha256"]
    return lineage, result.parsed_source_indices_sha256, result.points.tobytes()


def per_row_reference(rows, capacity, *, seed=17, scale=1.0):
    """Algorithm R as written in the first reader: one row, one decision."""
    rng = random.Random(seed)
    kept, parsed, digest = [], 0, hashlib.sha256()
    for index, row in enumerate(rows):
        point = tuple(float(v) * scale for v in row[:3])
        if not all(np.isfinite(point)):
            continue
        point = tuple(v if v else 0.0 for v in point)
        digest.update(struct.pack("<ddd", *point))
        parsed += 1
        if len(kept) < capacity:
            kept.append((index, point))
        else:
            slot = rng.randrange(parsed)
            if slot < capacity:
                kept[slot] = (index, point)
    kept.sort()
    return [k[0] for k in kept], [list(k[1]) for k in kept], digest.hexdigest()


def awkward_rows(n, seed=0):
    values = np.random.default_rng(seed).normal(scale=40, size=(n, 3))
    rows = [[float(v) for v in row] for row in values]
    for i in range(n):
        if i % 13 == 4:
            rows[i][i % 3] = [float("nan"), float("inf"), float("-inf")][i % 9 // 3]
        elif i % 17 == 2:
            rows[i][i % 3] = -0.0
    return rows


def test_ascii_digests_have_not_moved_since_the_committed_bundle():
    """Recorded on 2026-10-07 by the ASCII-only reader."""
    audits = REPO / "docs/audits"
    bundle = json.loads((audits / "2026-10-07-s5-local-synthetic-run-bundle.json").read_bytes())
    recorded = bundle["snapshot"]
    path = audits / "fixtures/2026-10-07-s5-synthetic-cylinder.ply"
    result = read(path, limits=limits(**recorded["reader_limits"]))
    assert result.lineage.model_dump(mode="json") == recorded["input_lineage"]
    assert result.parsed_source_indices_sha256 == recorded["parsed_source_indices_sha256"]


def test_ascii_digests_have_not_moved_for_a_sampled_file_with_gaps(tmp_path):
    """The literals came from the ASCII-only reader, before it read anything else:
    units, signed zero, rejected rows, colours, CRLF, trailing blanks, sampling."""
    rows = [
        f"{i * 0.37 - 5:.3f} {-(i % 7)}.5e-1 {'nan' if i % 11 == 3 else i} {i % 256} 0 255"
        for i in range(300)
    ]
    rows[5] = "-0 -0.0 0 1 2 3"
    head = ["ply", "format ascii 1.0", "comment golden", "element vertex 300"]
    head += ["property float x", "property double y", "property float32 z"]
    head += ["property uchar red", "property uint8 green", "property uchar blue", "end_header"]
    path = tmp_path / "golden.ply"
    path.write_bytes(("\r\n".join([*head, *rows]) + "\n \n").encode("ascii"))

    result = read(path, context("cm"), limits=limits(max_analysed_points=40))

    lineage = result.lineage
    assert lineage.original_file_sha256 == (
        "84c126d6949c47c478f780ccad48ab402912ceaed000a1dcb0bdf8de5099086f"
    )
    assert lineage.normalized_xyz_sha256 == (
        "5454956c1f8b91158d65ac5f9779bf406637afca8d84918e327a9ed5c8cd2793"
    )
    assert lineage.analysed_xyz_sha256 == (
        "993037791e051864d5931ce14f13c7e02eb44f84d4908caf536dc865557032a3"
    )
    assert lineage.sampling.source_indices_sha256 == (
        "4907aa40f6e18ae2021db552e4120d89c18abff82b675410c913dd6b4eb2243a"
    )
    assert result.parsed_source_indices_sha256 == (
        "a7b13380972220ff23f3d8be5a437d974515e11ae8773aff98ae9ce924e364b8"
    )
    assert (lineage.parsed_points, lineage.rejected_points) == (273, 27)


@pytest.mark.parametrize("units", ["m", "cm"])
@pytest.mark.parametrize("capacity", [1, 7, 64, 500, 5000])
@pytest.mark.parametrize("block_rows", [1, 7, 64, 100_000])
def test_every_encoding_and_block_size_keeps_the_rows_the_per_row_algorithm_keeps(
    tmp_path, monkeypatch, units, capacity, block_rows
):
    from pipeline.io import point_cloud

    monkeypatch.setattr(point_cloud, "BLOCK_ROWS", block_rows)
    rows = awkward_rows(500)
    budget = limits(max_analysed_points=capacity)
    results = [
        read(write_ply(tmp_path / f"{e}.ply", XYZ, rows, encoding=e), context(units), limits=budget)
        for e in ("ascii", *ORDERS)
    ]

    indices, points, digest = per_row_reference(rows, capacity, scale=1.0 if units == "m" else 0.01)
    for result in results:
        assert identity(result) == identity(results[0])
        assert result.source_indices.tolist() == indices
        assert result.points.tolist() == points
        assert result.lineage.normalized_xyz_sha256 == digest
        assert result.lineage.rejected_points == sum(not np.isfinite(r).all() for r in rows)


def test_float_coordinates_widen_before_the_unit_conversion(tmp_path):
    """0.01 applied in single precision is a different number."""
    columns = (("x", "float"), ("y", "float"), ("z", "double"))
    stored = [[float(np.float32(v)) for v in (35.3, 0.1)] + [200.7]]
    binary = write_ply(tmp_path / "b.ply", columns, stored, encoding="binary_little_endian")
    ascii_copy = write_ply(tmp_path / "a.ply", columns, stored)
    result = read(binary, context("cm"))
    assert result.points.tolist() == [[v * 0.01 for v in stored[0]]]
    assert identity(result) == identity(read(ascii_copy, context("cm")))


@pytest.mark.parametrize("encoding", ["ascii", *ORDERS])
def test_extra_columns_of_every_type_are_named_and_change_nothing(tmp_path, encoding):
    """Mixed widths on both sides of each coordinate: an offset that is out by one
    byte moves the point."""
    extras = [(f"scalar_{kind}", kind) for kind in TYPES]
    columns = [extras[0], XYZ[1], *extras[1:7], XYZ[0], *extras[7:], XYZ[2]]
    rows = [
        [1, 2.5, *([3] * 6), 1.5, *([4] * 9), 3.5],
        [5, -2.5, *([6] * 6), -1.5, *([7] * 9), 0.5],
    ]
    result = read(write_ply(tmp_path / "wide.ply", columns, rows, encoding=encoding))
    plain = read(write_ply(tmp_path / "xyz.ply", XYZ, [[1.5, 2.5, 3.5], [-1.5, -2.5, 0.5]]))
    assert identity(result) == identity(plain)
    assert result.discarded_properties == tuple(name for name, _ in extras)


@pytest.mark.parametrize("encoding", ["ascii", *ORDERS])
def test_a_label_column_is_dropped_by_name_and_cannot_influence_the_sample(tmp_path, encoding):
    columns = (*XYZ, ("scalar_treeID", "float"), ("class", "uchar"))
    points = awkward_rows(200)
    budget = limits(max_analysed_points=20)
    seen = []
    for tree, kind in ((0.0, 0), (float("nan"), 255)):
        rows = [[*p, tree, kind] for p in points]
        seen.append(
            read(write_ply(tmp_path / "l.ply", columns, rows, encoding=encoding), limits=budget)
        )
    assert identity(seen[0]) == identity(seen[1])
    assert seen[0].reference_labels is None
    assert seen[0].discarded_properties == ("scalar_treeID", "class")


@pytest.mark.parametrize("encoding", ["ascii", *ORDERS])
def test_what_cloudcompare_writes_by_default_is_read(tmp_path, encoding):
    before = ("comment Created by CloudCompare v2.12.4 (Kyiv)", "comment", "obj_info")
    after = ("element face 0", "property list uchar int vertex_indices")
    columns = (
        *XYZ,
        ("red", "uchar"),
        ("alpha", "uchar"),
        ("nx", "float"),
        ("scalar_Intensity", "float"),
    )
    rows = [[1.5, 2.0, 3.0, 9, 255, 0.5, 11.0]]
    path = write_ply(
        tmp_path / "cc.ply",
        columns,
        rows,
        encoding=encoding,
        before=before,
        after=after,
        eol="\r\n",
    )
    result = read(path)
    assert result.points.tolist() == [[1.5, 2.0, 3.0]]
    assert result.discarded_properties == ("red", "alpha", "nx", "scalar_Intensity")


@pytest.mark.parametrize(
    "path", sorted((REPO / "apps/web/public/demo").glob("*.ply")), ids=lambda p: p.name
)
def test_every_cloud_the_site_ships_can_be_read(path):
    result = read(path, limits=limits(max_analysed_points=1000))
    declared = int(path.read_bytes()[:2000].split(b"element vertex ")[1].split()[0])
    assert result.lineage.parsed_points == declared
    assert result.lineage.original_file_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_a_nonfinite_binary_row_is_rejected_quietly(tmp_path):
    """A signalling NaN makes NumPy warn when it is widened, and the CLI has nothing
    to say on stderr about a row it already counts."""
    columns = (("x", "float"), ("y", "float"), ("z", "float"))
    path = write_ply(
        tmp_path / "nan.ply", columns, [[1, 2, 3]] * 3, encoding="binary_little_endian"
    )
    data = bytearray(path.read_bytes())
    data[-24:-20] = struct.pack("<I", 0x7F800001)
    path.write_bytes(data)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = read(path, context("cm"))
    assert result.rejected_records == {"NONFINITE_XYZ": 1}
    assert result.source_indices.tolist() == [0, 2]


# --- Elements other than vertex ---------------------------------------------

FACES = ("element face {}", "property list uchar int vertex_indices")
CAMERA = ("element camera 1", "property float view_px", "property int viewportx")


@pytest.mark.parametrize("encoding", ["ascii", *ORDERS])
def test_an_element_without_records_is_ignored_wherever_it_is(tmp_path, encoding):
    empty = (FACES[0].format(0), FACES[1])
    result = read(
        write_ply(
            tmp_path / "e.ply",
            XYZ,
            [[1.0, 2.0, 3.0]],
            encoding=encoding,
            before=empty,
            after=("element edge 0", "property int vertex1"),
        )
    )
    assert result.lineage.source_points == 1
    assert result.discarded_properties == ()


@pytest.mark.parametrize(
    "encoding,record",
    [
        ("ascii", b"0.5 7\n"),
        ("binary_little_endian", struct.pack("<fi", 0.5, 7)),
        ("binary_big_endian", struct.pack(">fi", 0.5, 7)),
    ],
)
def test_fixed_size_records_after_the_cloud_are_counted_named_and_dropped(
    tmp_path, encoding, record
):
    """PCL writes one camera record after the vertices unless told not to."""

    def made(tail):
        return write_ply(
            tmp_path / "pcl.ply", XYZ, [[1.0, 2.0, 3.0]], encoding=encoding, after=CAMERA, tail=tail
        )

    path = made(record)
    result = read(path)
    assert result.points.tolist() == [[1.0, 2.0, 3.0]]
    assert result.discarded_properties == ("camera.view_px", "camera.viewportx")
    assert result.lineage.original_file_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert refusal(made(b"")) == "RECORD_COUNT_MISMATCH"
    assert refusal(made(record + record)) == "RECORD_COUNT_MISMATCH"
    assert refusal(made(record[:-2])) in {"RECORD_COUNT_MISMATCH", "MALFORMED_RECORD"}


@pytest.mark.parametrize("encoding", ["ascii", *ORDERS])
@pytest.mark.parametrize(
    "where,lines",
    [
        ("before", (FACES[0].format(1), FACES[1])),
        ("before", CAMERA),
        ("after", (FACES[0].format(1), FACES[1])),
        ("after", ("element mystery 9",)),
        ("after", ("element vertex 1", "property float x")),
        ("after", ("element face 0", "property list uchar quaternion vertex_indices")),
        ("after", ("element face 0", "element face 0")),
    ],
    ids=[
        "faces first",
        "camera first",
        "mesh",
        "records of no size",
        "two clouds",
        "bad list",
        "repeated element",
    ],
)
def test_an_element_that_cannot_be_stepped_over_exactly_is_refused(
    tmp_path, encoding, where, lines
):
    path = write_ply(
        tmp_path / "x.ply", XYZ, [[1.0, 2.0, 3.0]], encoding=encoding, **{where: lines}
    )
    assert refusal(path) == "UNSUPPORTED_LAYOUT"


# --- Malformed input --------------------------------------------------------


@pytest.mark.parametrize("encoding", ["ascii", *ORDERS])
@pytest.mark.parametrize(
    "line",
    [
        "property list uchar float ring",
        "property int64 id",
        "property float",
        "property float a b",
        "property float x",
        "property int z",
    ],
)
def test_a_vertex_property_that_cannot_be_skipped_safely_is_refused(tmp_path, encoding, line):
    """An unknown size moves every byte after it, and a repeated name hides a column."""
    columns = (("x", "double"), ("y", "double")) if line.endswith(" z") else XYZ
    path = write_ply(tmp_path / "p.ply", columns, [], encoding=encoding, count=1, after=(line,))
    assert refusal(path) == "UNSUPPORTED_LAYOUT"


@pytest.mark.parametrize("encoding", list(ORDERS))
@pytest.mark.parametrize("damage", [-24, -23, -1, 1, 24], ids=lambda n: f"{n:+d} bytes")
def test_a_binary_body_must_be_exactly_the_declared_size(tmp_path, encoding, damage):
    path = write_ply(tmp_path / "b.ply", XYZ, [[1.0, 2.0, 3.0]] * 3, encoding=encoding)
    data = path.read_bytes()
    # Whitespace after an ASCII body is layout. After a binary one it is data.
    path.write_bytes(data[:damage] if damage < 0 else data + b"\n" * damage)
    assert refusal(path) == "RECORD_COUNT_MISMATCH"


def test_a_body_that_looks_like_a_header_is_still_a_body(tmp_path):
    columns = (("x", "double"), ("y", "double"), ("z", "double"), ("note", "double"))
    rows = [[1.0, 2.0, 3.0, 0.0]] * 2
    path = write_ply(tmp_path / "b.ply", columns, rows, encoding="binary_little_endian")
    data = path.read_bytes()
    path.write_bytes(data[:-8] + b"\nply\n\r\n ")
    assert read(path).points.tolist() == [[1.0, 2.0, 3.0]] * 2


@pytest.mark.parametrize(
    "line,code",
    [
        ("format binary_little_endian 1.1", "UNSUPPORTED_FORMAT"),
        ("format binary 1.0", "UNSUPPORTED_FORMAT"),
        ("format ascii 1.0 extra", "UNSUPPORTED_FORMAT"),
    ],
)
def test_other_formats_are_a_controlled_refusal(tmp_path, line, code):
    path = cloud(tmp_path, ["1 2 3"])
    path.write_bytes(path.read_bytes().replace(b"format ascii 1.0", line.encode("ascii")))
    assert refusal(path) == code


def test_a_property_name_that_cannot_be_printed_is_refused(tmp_path):
    """Names are copied into the report, and from there to a terminal or a page."""
    columns = (*XYZ, ("a\x1b[31m", "float"))
    path = write_ply(tmp_path / "n.ply", columns, [[1.0, 2.0, 3.0, 4.0]])
    assert refusal(path) == "MALFORMED_HEADER"


def test_byte_and_point_budgets_hold_for_a_binary_file(tmp_path):
    rows = [[1.0, 2.0, 3.0]] * 100
    path = write_ply(tmp_path / "b.ply", XYZ, rows, encoding="binary_little_endian")
    size = path.stat().st_size
    assert read(path, limits=limits(max_file_bytes=size)).lineage.source_points == 100
    assert refusal(path, limits=limits(max_file_bytes=size - 1)) == "FILE_BYTE_LIMIT"
    assert refusal(path, limits=limits(max_header_bytes=60)) == "HEADER_BYTE_LIMIT"
    assert refusal(path, limits=limits(max_source_points=99)) == "SOURCE_POINT_LIMIT"


def test_memory_follows_the_sample_not_the_file_or_the_header(tmp_path):
    columns = (*XYZ, *((f"s{i}", "double") for i in range(20)))
    dtype = np.dtype([(name, "<f8") for name, _ in columns])
    path = write_ply(
        tmp_path / "big.ply", columns, [], encoding="binary_little_endian", count=100_000
    )
    path.write_bytes(path.read_bytes() + np.zeros(100_000, dtype=dtype).tobytes())
    claims = write_ply(
        tmp_path / "claims.ply", XYZ, [], encoding="binary_little_endian", count=2_000_000
    )
    tracemalloc.start()
    try:
        read(path, limits=limits(max_analysed_points=100))
        assert (
            refusal(claims, limits=limits(max_analysed_points=2_000_000)) == "RECORD_COUNT_MISMATCH"
        )
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert path.stat().st_size > 18_000_000
    assert peak < 6_000_000
