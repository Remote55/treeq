"""Streaming PLY reader, one unit conversion and one reservoir sample.

ASCII decimal coordinates are interpreted as binary64 whatever type the header
declares; binary ones are widened to it exactly. Neither says anything about
scanner precision. Source row IDs include rejected vertices. Every other column
is skipped and named, never read: no datum subtraction, label inference or
wood/leaf classification.
"""

from __future__ import annotations

import hashlib
import random
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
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
#: PLY's scalar type names, both spellings, as NumPy codes.
SCALAR_TYPES = {
    "char": "i1", "uchar": "u1", "short": "i2", "ushort": "u2",
    "int8": "i1", "uint8": "u1", "int16": "i2", "uint16": "u2",
    "int": "i4", "uint": "u4", "float": "f4", "double": "f8",
    "int32": "i4", "uint32": "u4", "float32": "f4", "float64": "f8",
}  # fmt: skip
#: Body encodings, as the NumPy byte order a record is read with.
BYTE_ORDERS = {"ascii": None, "binary_little_endian": "<", "binary_big_endian": ">"}
#: Rows held at once. Neither bound changes a result, only memory and speed. The
#: second is for wide records: a header may declare thousands of columns.
BLOCK_ROWS = 8192
BLOCK_BYTES = 1024 * 1024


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


@dataclass
class _Element:
    name: str
    count: int
    names: list[str] = field(default_factory=list)
    types: list[str] = field(default_factory=list)

    @property
    def record_bytes(self) -> int:
        return sum(np.dtype(code).itemsize for code in self.types)


class _BoundedStream:
    """Counts and hashes every byte it hands out, and refuses past the limits."""

    def __init__(self, stream: BinaryIO, limits: ReadLimits):
        self.stream = stream
        self.limits = limits
        self.bytes_read = 0
        self.hasher = hashlib.sha256()

    def line(self, *, header: bool = False) -> bytes:
        available = self.limits.max_file_bytes - self.bytes_read
        read_limit = min(self.limits.max_line_bytes + 1, available + 1)
        if header:
            read_limit = min(read_limit, self.limits.max_header_bytes - self.bytes_read + 1)
        raw = self._taken(self.stream.readline(read_limit))
        if len(raw) > self.limits.max_line_bytes:
            raise PointCloudInputError("LINE_BYTE_LIMIT")
        if header and self.bytes_read > self.limits.max_header_bytes:
            raise PointCloudInputError("HEADER_BYTE_LIMIT")
        return raw

    def block(self, size: int) -> bytes:
        """Exactly ``size`` bytes, or a refusal: a short file is a truncated one."""
        available = self.limits.max_file_bytes - self.bytes_read
        raw = self._taken(self.stream.read(min(size, available + 1)))
        if len(raw) != size:
            raise PointCloudInputError("RECORD_COUNT_MISMATCH")
        return raw

    def _taken(self, raw: bytes) -> bytes:
        self.bytes_read += len(raw)
        if self.bytes_read > self.limits.max_file_bytes:
            raise PointCloudInputError("FILE_BYTE_LIMIT")
        self.hasher.update(raw)
        return raw


class _Reservoir:
    """Algorithm R: one draw per finite row past the capacity, in source order.

    The draws stay one at a time. Which rows are kept is part of a run's
    identity, so a block must consume the generator as single rows would.
    """

    def __init__(self, capacity: int, seed: int):
        self.capacity = capacity
        self.rng = random.Random(seed)
        self.seen = 0
        self.rows: list[NDArray[np.int64]] = []
        self.points: list[NDArray[np.float64]] = []

    def add(self, rows: NDArray[np.int64], points: NDArray[np.float64]) -> None:
        free = max(0, self.capacity - self.seen)
        if free:
            self.rows.append(rows[:free])
            self.points.append(points[:free])
            self.seen += len(rows[:free])
            if self.seen < self.capacity:
                return
            # Full, once. From here on the kept rows are replaced in place.
            self.rows = [np.concatenate(self.rows)]
            self.points = [np.concatenate(self.points)]
        for i in range(free, len(rows)):
            self.seen += 1
            slot = self.rng.randrange(self.seen)
            if slot < self.capacity:
                self.rows[0][slot] = rows[i]
                self.points[0][slot] = points[i]

    def in_source_order(self) -> tuple[NDArray[np.uint64], NDArray[np.float64]]:
        rows, points = np.concatenate(self.rows), np.concatenate(self.points)
        order = np.argsort(rows)
        return rows[order].astype(np.uint64), points[order]


def _element(tokens: list[str], earlier: list[_Element], limits: ReadLimits) -> _Element:
    if len(tokens) != 3 or tokens[1] in {element.name for element in earlier}:
        raise PointCloudInputError("UNSUPPORTED_LAYOUT")
    name, digits = tokens[1:]
    try:
        if re.fullmatch(r"[0-9]+", digits) is None:
            raise ValueError("decimal record count")
        count = int(digits)
    except ValueError as error:
        raise PointCloudInputError("MALFORMED_HEADER") from error
    if name == "vertex":
        if count > limits.max_source_points:
            raise PointCloudInputError("SOURCE_POINT_LIMIT")
    elif count and all(element.name != "vertex" for element in earlier):
        raise PointCloudInputError("UNSUPPORTED_LAYOUT")
    return _Element(name, count)


def _add_property(element: _Element, tokens: list[str]) -> None:
    vertex = element.name == "vertex"
    if tokens[1:2] == ["list"] and len(tokens) == 5:
        # A list has no fixed size, so it is only let through where there are no
        # records to step over. A file with faces in it is a mesh: its vertices
        # may be reconstructed, nothing in the file says, and this protocol
        # measures scanner returns.
        known = {tokens[2], tokens[3]} <= SCALAR_TYPES.keys()
        if vertex or element.count or not known:
            raise PointCloudInputError("UNSUPPORTED_LAYOUT")
    elif len(tokens) == 3 and tokens[1] in SCALAR_TYPES:
        code = SCALAR_TYPES[tokens[1]]
        if vertex and tokens[2] in {"x", "y", "z"} and code not in {"f4", "f8"}:
            raise PointCloudInputError("UNSUPPORTED_LAYOUT")
        element.types.append(code)
    else:
        raise PointCloudInputError("UNSUPPORTED_LAYOUT")
    if tokens[-1] in element.names:
        raise PointCloudInputError("UNSUPPORTED_LAYOUT")
    element.names.append(tokens[-1])


def _header(stream: _BoundedStream) -> tuple[str | None, _Element, list[_Element]]:
    """The body's byte order (None for ASCII), the vertices, and what follows them."""
    if stream.line(header=True).rstrip(b"\r\n") != b"ply":
        raise PointCloudInputError("UNSUPPORTED_FORMAT")
    encoding = None
    elements: list[_Element] = []
    while True:
        raw = stream.line(header=True)
        if not raw:
            raise PointCloudInputError("MALFORMED_HEADER")
        # Free text in any encoding, and it may be empty.
        if raw.split(None, 1)[:1] in ([b"comment"], [b"obj_info"]):
            continue
        try:
            tokens = raw.decode("ascii").split()
        except UnicodeDecodeError as error:
            raise PointCloudInputError("MALFORMED_HEADER") from error
        # Property names go into the report, and from there to terminals and pages.
        if not all(token.isprintable() for token in tokens):
            raise PointCloudInputError("MALFORMED_HEADER")
        if tokens == ["end_header"]:
            break
        if tokens[:1] == ["format"]:
            if encoding or elements or len(tokens) != 3 or tokens[2] != "1.0":
                raise PointCloudInputError("UNSUPPORTED_FORMAT")
            if tokens[1] not in BYTE_ORDERS:
                raise PointCloudInputError("UNSUPPORTED_FORMAT")
            encoding = tokens[1]
        elif tokens[:1] == ["element"] and encoding:
            elements.append(_element(tokens, elements, stream.limits))
        elif tokens[:1] == ["property"] and elements:
            _add_property(elements[-1], tokens)
        else:
            raise PointCloudInputError("UNSUPPORTED_LAYOUT")
    position = next((i for i, e in enumerate(elements) if e.name == "vertex"), None)
    if encoding is None or position is None:
        raise PointCloudInputError("MALFORMED_HEADER")
    vertex, trailing = elements[position], [e for e in elements[position + 1 :] if e.count]
    if not {"x", "y", "z"} <= set(vertex.names):
        raise PointCloudInputError("MALFORMED_HEADER")
    if any(not element.names for element in trailing):
        raise PointCloudInputError("UNSUPPORTED_LAYOUT")
    return BYTE_ORDERS[encoding], vertex, trailing


def _ascii_blocks(stream: _BoundedStream, vertex: _Element) -> Iterator[NDArray[np.float64]]:
    xyz_positions = [vertex.names.index(axis) for axis in ("x", "y", "z")]
    color_positions = [
        i
        for i, (name, code) in enumerate(zip(vertex.names, vertex.types, strict=True))
        if name in {"red", "green", "blue"} and code == "u1"
    ]
    rows: list[list[float]] = []
    for _ in range(vertex.count):
        raw = stream.line()
        if not raw:
            raise PointCloudInputError("RECORD_COUNT_MISMATCH")
        try:
            columns = raw.decode("ascii").split()
            if len(columns) != len(vertex.names):
                raise ValueError("record width")
            if any(DECIMAL.fullmatch(columns[i]) is None for i in xyz_positions):
                raise ValueError("decimal coordinate spelling")
            rows.append([float(columns[i]) for i in xyz_positions])
            # Byte colours keep the check they have always had. Any other column
            # is only counted: what a discarded label or scalar holds must not
            # decide anything, including whether the file is read.
            for i in color_positions:
                if re.fullmatch(r"[0-9]+", columns[i]) is None:
                    raise ValueError("decimal color spelling")
                if not 0 <= int(columns[i]) <= 255:
                    raise ValueError("color range")
        except (UnicodeDecodeError, ValueError) as error:
            raise PointCloudInputError("MALFORMED_RECORD") from error
        if len(rows) == BLOCK_ROWS:
            yield np.array(rows, dtype=np.float64)
            rows = []
    if rows:
        yield np.array(rows, dtype=np.float64)


def _binary_blocks(
    stream: _BoundedStream, vertex: _Element, byte_order: str
) -> Iterator[NDArray[np.float64]]:
    sizes = [np.dtype(code).itemsize for code in vertex.types]
    columns = [vertex.names.index(axis) for axis in ("x", "y", "z")]
    # Only the coordinates are given to NumPy. The bytes between them are padding.
    record = np.dtype(
        {
            "names": ["x", "y", "z"],
            "formats": [byte_order + vertex.types[i] for i in columns],
            "offsets": [sum(sizes[:i]) for i in columns],
            "itemsize": vertex.record_bytes,
        }
    )
    step = max(1, min(BLOCK_ROWS, BLOCK_BYTES // vertex.record_bytes))
    for first in range(0, vertex.count, step):
        size = min(step, vertex.count - first) * vertex.record_bytes
        table = np.frombuffer(stream.block(size), dtype=record)
        # Widened one by one, before any arithmetic, so a float32 x beside a
        # double y converts exactly. A signalling NaN would warn; it is counted
        # with the other nonfinite rows instead.
        with np.errstate(invalid="ignore"):
            xyz = np.stack([table[axis].astype(np.float64) for axis in ("x", "y", "z")], axis=1)
        yield xyz


def _finish(stream: _BoundedStream, trailing: list[_Element], byte_order: str | None) -> None:
    """Step over records after the vertices by their exact size, then demand the end."""
    for element in trailing:
        if byte_order is None:
            for _ in range(element.count):
                raw = stream.line()
                if not raw:
                    raise PointCloudInputError("RECORD_COUNT_MISMATCH")
                if len(raw.split()) != len(element.names):
                    raise PointCloudInputError("MALFORMED_RECORD")
        else:
            left = element.count * element.record_bytes
            while left:
                left -= len(stream.block(min(left, BLOCK_BYTES)))
    while raw := stream.line():
        # Blank lines after an ASCII body are layout. After a binary one they
        # are bytes the header does not account for.
        if byte_order is not None or raw.strip():
            raise PointCloudInputError("RECORD_COUNT_MISMATCH")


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
    reservoir = _Reservoir(limits.max_analysed_points, seed)
    normalized_hash = hashlib.sha256()
    parsed_indices_hash = hashlib.sha256()
    source_rows = 0
    scale = 1.0 if request.input.units == "m" else 0.01
    try:
        if path.stat().st_size > limits.max_file_bytes:
            raise PointCloudInputError("FILE_BYTE_LIMIT")
        with path.open("rb") as source:
            stream = _BoundedStream(source, limits)
            byte_order, vertex, trailing = _header(stream)
            blocks = (
                _ascii_blocks(stream, vertex)
                if byte_order is None
                else _binary_blocks(stream, vertex, byte_order)
            )
            for block in blocks:
                xyz = block * scale
                finite = np.isfinite(xyz).all(axis=1)
                points = xyz[finite]
                # A signed zero has no coordinate displacement, hence one hash.
                points[points == 0.0] = 0.0
                rows = source_rows + np.flatnonzero(finite)
                normalized_hash.update(points.astype("<f8").tobytes())
                parsed_indices_hash.update(rows.astype("<u8").tobytes())
                reservoir.add(rows, points)
                source_rows += len(xyz)
            _finish(stream, trailing, byte_order)
            file_hash = stream.hasher.hexdigest()
    except OSError as error:
        raise PointCloudInputError("INPUT_IO_ERROR") from error
    if expected_file_sha256 is not None and expected_file_sha256 != file_hash:
        raise PointCloudInputError("INPUT_HASH_MISMATCH")
    parsed = reservoir.seen
    rejected = source_rows - parsed
    if not parsed:
        raise PointCloudInputError("NO_FINITE_POINTS")
    indices, points = reservoir.in_source_order()
    sampled = parsed > len(points)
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
        source_points=source_rows,
        parsed_points=parsed,
        rejected_points=rejected,
        analysed_points=len(points),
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
        discarded_properties=(
            *(name for name in vertex.names if name not in {"x", "y", "z"}),
            *(f"{element.name}.{name}" for element in trailing for name in element.names),
        ),
        declared_datum_m=datum * scale if datum is not None else None,
        limits=limits,
    )
