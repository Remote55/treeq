"""Streaming ASCII PLY reader, one unit conversion and one reservoir sample.

ASCII decimal coordinates are interpreted as binary64; declared float/double
property names do not imply scanner precision. Source row IDs include rejected
vertices. No datum subtraction, label inference or wood/leaf classification.
"""

from __future__ import annotations

import hashlib
import math
import random
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import numpy as np
from numpy.typing import NDArray
from treeq_contracts import RunRequest, digest
from treeq_contracts.report import EffectiveLimits, InputLineage, Sampling, Transform

MAX_SAFE_INTEGER = 9_007_199_254_740_991
DECIMAL = re.compile(
    r"[+-]?(?:(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|nan|inf(?:inity)?)",
    re.IGNORECASE,
)


class PointCloudInputError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class ReadLimits:
    max_file_bytes: int
    max_header_bytes: int
    max_line_bytes: int
    max_source_points: int
    max_analysed_points: int

    def __post_init__(self) -> None:
        for value in vars(self).values():
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 < value <= MAX_SAFE_INTEGER
            ):
                raise ValueError("Invalid service-owned reader limit")


@dataclass(frozen=True)
class PointCloudInput:
    points: NDArray[np.float64]
    source_indices: NDArray[np.uint64]
    parsed_source_indices_sha256: str
    lineage: InputLineage
    rejected_records: dict[str, int]
    discarded_properties: tuple[str, ...]
    declared_datum_m: float | None
    limits: ReadLimits
    reference_labels: None = None


class _BoundedLines:
    def __init__(self, stream: BinaryIO, limits: ReadLimits):
        self.stream = stream
        self.limits = limits
        self.bytes_read = 0
        self.hasher = hashlib.sha256()

    def read(self, *, header: bool = False) -> bytes:
        available = self.limits.max_file_bytes - self.bytes_read
        read_limit = min(self.limits.max_line_bytes + 1, available + 1)
        if header:
            read_limit = min(read_limit, self.limits.max_header_bytes - self.bytes_read + 1)
        raw = self.stream.readline(read_limit)
        self.bytes_read += len(raw)
        if self.bytes_read > self.limits.max_file_bytes:
            raise PointCloudInputError("FILE_BYTE_LIMIT")
        if len(raw) > self.limits.max_line_bytes:
            raise PointCloudInputError("LINE_BYTE_LIMIT")
        if header and self.bytes_read > self.limits.max_header_bytes:
            raise PointCloudInputError("HEADER_BYTE_LIMIT")
        self.hasher.update(raw)
        return raw


def _header(lines: _BoundedLines) -> tuple[int, list[str]]:
    if lines.read(header=True).rstrip(b"\r\n") != b"ply":
        raise PointCloudInputError("UNSUPPORTED_FORMAT")
    count = None
    names: list[str] = []
    have_format = False
    while True:
        raw = lines.read(header=True)
        if not raw:
            raise PointCloudInputError("MALFORMED_HEADER")
        if raw.startswith((b"comment ", b"obj_info ")):
            continue
        try:
            tokens = raw.decode("ascii").split()
        except UnicodeDecodeError as error:
            raise PointCloudInputError("MALFORMED_HEADER") from error
        if tokens == ["end_header"]:
            break
        if tokens[:1] == ["format"]:
            if tokens != ["format", "ascii", "1.0"] or have_format or count is not None:
                raise PointCloudInputError("UNSUPPORTED_FORMAT")
            have_format = True
        elif tokens[:1] == ["element"]:
            if not have_format or len(tokens) != 3 or tokens[1] != "vertex" or count is not None:
                raise PointCloudInputError("UNSUPPORTED_LAYOUT")
            try:
                if re.fullmatch(r"[0-9]+", tokens[2]) is None:
                    raise ValueError("decimal vertex count")
                count = int(tokens[2])
            except ValueError as error:
                raise PointCloudInputError("MALFORMED_HEADER") from error
            if count < 0:
                raise PointCloudInputError("MALFORMED_HEADER")
            if count > lines.limits.max_source_points:
                raise PointCloudInputError("SOURCE_POINT_LIMIT")
        elif tokens[:1] == ["property"]:
            if count is None or len(tokens) != 3 or tokens[2] in names:
                raise PointCloudInputError("UNSUPPORTED_LAYOUT")
            coordinate = tokens[2] in {"x", "y", "z"} and tokens[1] in {
                "float",
                "double",
                "float32",
                "float64",
            }
            color = tokens[2] in {"red", "green", "blue"} and tokens[1] in {"uchar", "uint8"}
            if not coordinate and not color:
                raise PointCloudInputError("UNSUPPORTED_LAYOUT")
            names.append(tokens[2])
        else:
            raise PointCloudInputError("UNSUPPORTED_LAYOUT")
    if not have_format or count is None or not {"x", "y", "z"} <= set(names):
        raise PointCloudInputError("MALFORMED_HEADER")
    return count, names


def read_point_cloud(
    path: Path,
    request: RunRequest,
    *,
    limits: ReadLimits,
    seed: int,
    expected_file_sha256: str | None = None,
) -> PointCloudInput:
    request = RunRequest.model_validate(request)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= MAX_SAFE_INTEGER:
        raise ValueError("Invalid service-owned seed")
    rng = random.Random(seed)
    retained: list[tuple[int, tuple[float, float, float]]] = []
    normalized_hash = hashlib.sha256()
    parsed_indices_hash = hashlib.sha256()
    parsed = 0
    rejected = 0
    scale = 1.0 if request.input.units == "m" else 0.01
    try:
        if path.stat().st_size > limits.max_file_bytes:
            raise PointCloudInputError("FILE_BYTE_LIMIT")
        with path.open("rb") as stream:
            lines = _BoundedLines(stream, limits)
            source_count, names = _header(lines)
            xyz_positions = [names.index(axis) for axis in ("x", "y", "z")]
            color_positions = [
                i for i, name in enumerate(names) if name in {"red", "green", "blue"}
            ]
            for source_row in range(source_count):
                raw = lines.read()
                if not raw:
                    raise PointCloudInputError("RECORD_COUNT_MISMATCH")
                try:
                    columns = raw.decode("ascii").split()
                    if len(columns) != len(names):
                        raise ValueError("record width")
                    if any(DECIMAL.fullmatch(columns[i]) is None for i in xyz_positions):
                        raise ValueError("decimal coordinate spelling")
                    xyz = tuple(float(columns[i]) * scale for i in xyz_positions)
                    for i in color_positions:
                        if re.fullmatch(r"[0-9]+", columns[i]) is None:
                            raise ValueError("decimal color spelling")
                        if not 0 <= int(columns[i]) <= 255:
                            raise ValueError("color range")
                except (UnicodeDecodeError, ValueError, OverflowError) as error:
                    raise PointCloudInputError("MALFORMED_RECORD") from error
                if not all(math.isfinite(value) for value in xyz):
                    rejected += 1
                    continue
                # A signed zero has no coordinate displacement, hence one hash.
                point = (
                    xyz[0] if xyz[0] else 0.0,
                    xyz[1] if xyz[1] else 0.0,
                    xyz[2] if xyz[2] else 0.0,
                )
                normalized_hash.update(struct.pack("<ddd", *point))
                parsed_indices_hash.update(struct.pack("<Q", source_row))
                parsed += 1
                if len(retained) < limits.max_analysed_points:
                    retained.append((source_row, point))
                else:
                    selected = rng.randrange(parsed)
                    if selected < limits.max_analysed_points:
                        retained[selected] = (source_row, point)
            while raw := lines.read():
                if raw.strip():
                    raise PointCloudInputError("RECORD_COUNT_MISMATCH")
            file_hash = lines.hasher.hexdigest()
    except OSError as error:
        raise PointCloudInputError("INPUT_IO_ERROR") from error
    if expected_file_sha256 is not None and expected_file_sha256 != file_hash:
        raise PointCloudInputError("INPUT_HASH_MISMATCH")
    if not parsed:
        raise PointCloudInputError("NO_FINITE_POINTS")
    retained.sort(key=lambda item: item[0])
    points = np.asarray([item[1] for item in retained], dtype=np.float64)
    indices = np.asarray([item[0] for item in retained], dtype=np.uint64)
    sampled = parsed > len(retained)
    sampling = Sampling(
        method="reservoir.v1" if sampled else "all",
        seed=seed if sampled else None,
        source_indices_sha256=hashlib.sha256(indices.astype("<u8").tobytes()).hexdigest()
        if sampled
        else None,
    )
    transform = Transform(
        version="treeq.transform.v1",
        source_units=request.input.units,
        axes=request.input.axes,
        target_units="m",
    )
    lineage = InputLineage(
        original_file_sha256=file_hash,
        source_points=source_count,
        parsed_points=parsed,
        rejected_points=rejected,
        analysed_points=len(retained),
        normalized_xyz_sha256=normalized_hash.hexdigest(),
        analysed_xyz_sha256=hashlib.sha256(points.astype("<f8").tobytes()).hexdigest(),
        transform=transform,
        transform_digest=digest(transform.model_dump(mode="json")),
        sampling=sampling,
        effective_limits=EffectiveLimits(
            max_source_points=limits.max_source_points,
            max_analysed_points=limits.max_analysed_points,
        ),
    )
    points.setflags(write=False)
    indices.setflags(write=False)
    datum = request.input.datum.source_z
    return PointCloudInput(
        points=points,
        source_indices=indices,
        parsed_source_indices_sha256=parsed_indices_hash.hexdigest(),
        lineage=lineage,
        rejected_records={"NONFINITE_XYZ": rejected} if rejected else {},
        discarded_properties=tuple(names[i] for i in color_positions),
        declared_datum_m=datum * scale if datum is not None else None,
        limits=limits,
    )
