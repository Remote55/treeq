"""Score the plot pipeline's early stages against labelled real plots.

Stages 1-5 had never been checked on a real plot: both published cohorts are
single trees, already cut out of their stand. This module holds the scoring, and
docs/ml/PLOT_EVALUATION_PROTOCOL.md holds the rules, which were committed before
any labelled plot was opened.

`run_shipped_pipeline` records what `process_points` itself computed rather than
calling the stages again with parameters copied out of main.py. A copy would go
on passing after the product changed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

GROUND, WOOD, LEAF = 1, 2, 3
LABELLED = (GROUND, WOOD, LEAF)

MAX_POINTS = 200_000
SAMPLE_SEED = 0
MATCH_IOU = 0.5
#: A reference tree the thinned cloud barely touches cannot be found or missed.
MIN_REFERENCE_POINTS = 10
#: tlsep reads 20 neighbours; below that it labels everything wood by design.
MIN_WOOD_LEAF_POINTS = 20
EXTENT_BANDS_M = ((0.0, 10.0), (10.0, 20.0), (20.0, float("inf")))

_PLY_TYPES = {"float": "<f4", "double": "<f8", "int": "<i4", "uint": "<u4", "uchar": "u1"}


@dataclass(frozen=True)
class LabelledPlot:
    points: np.ndarray
    semantic: np.ndarray
    tree_id: np.ndarray
    source_points: int


def read_labelled_plot(path: str | Path, *, max_points: int = MAX_POINTS) -> LabelledPlot:
    """Read a FOR-instance V2 plot, thinned the way the product thins an upload."""
    raw = Path(path).read_bytes()
    marker = b"end_header\n"
    end = raw.index(marker) + len(marker)
    lines = raw[:end].decode("ascii").splitlines()
    if "format binary_little_endian 1.0" not in lines:
        raise ValueError("expected a binary little-endian PLY")
    count = next(int(line.split()[2]) for line in lines if line.startswith("element vertex"))
    layout = [
        (line.split()[2], _PLY_TYPES[line.split()[1]])
        for line in lines
        if line.startswith("property")
    ]
    table = np.frombuffer(raw, dtype=layout, count=count, offset=end)
    if count > max_points:
        # The same generator, seed and call as field_eval's loader, so these are
        # the points a user's upload of this file would have been measured on.
        chosen = np.random.default_rng(SAMPLE_SEED).choice(count, max_points, replace=False)
        table = table[chosen]
    points = np.column_stack([table["x"], table["y"], table["z"]]).astype(np.float64)
    return LabelledPlot(
        points, table["semantic_seg"].astype(int), table["treeID"].astype(int), count
    )


@dataclass(frozen=True)
class ShippedRun:
    ground: np.ndarray
    segment: np.ndarray
    #: Diameter in cm of each segment given one.
    reported: dict[int, float]
    excluded: dict[int, str]


def run_shipped_pipeline(points: np.ndarray) -> ShippedRun:
    """Run `process_points` and keep the per-point answers it normally discards."""
    from pipeline import ground_classification, tree_segmentation
    from pipeline.main import process_points

    kept: dict[str, np.ndarray] = {}

    def record(name: str, function: Any) -> Any:
        def wrapper(*args: Any, **kwargs: Any) -> np.ndarray:
            kept[name] = function(*args, **kwargs)
            return kept[name]

        return wrapper

    classify = ground_classification.classify_ground_array
    segment = tree_segmentation.segment_trees
    with (
        mock.patch.object(
            ground_classification, "classify_ground_array", record("ground", classify)
        ),
        mock.patch.object(tree_segmentation, "segment_trees", record("segment", segment)),
    ):
        result = process_points(points)
    return ShippedRun(
        ground=np.asarray(kept["ground"], dtype=bool),
        segment=np.asarray(kept["segment"]),
        reported={tree.tree_id: tree.dbh_cm for tree in result.trees},
        excluded={
            item.tree_id: item.reason_code for item in result.diagnostics.excluded_segments
        },
    )


def score_ground(predicted: np.ndarray, semantic: np.ndarray) -> dict[str, int]:
    """Confusion counts for ground, over labelled points only."""
    labelled = np.isin(semantic, LABELLED)
    truth = semantic == GROUND
    return {
        "tp": int((predicted & truth & labelled).sum()),
        "fp": int((predicted & ~truth & labelled).sum()),
        "fn": int((~predicted & truth & labelled).sum()),
    }


def score_trees(
    segment: np.ndarray, tree_id: np.ndarray, semantic: np.ndarray, z: np.ndarray
) -> dict[str, Any]:
    """Match predicted segments to reference trees by point IoU, one to one."""
    scored = np.isin(semantic, LABELLED)
    segment = np.where(scored, segment, 0)
    reference = np.where(scored & (tree_id > 0), tree_id, 0)

    reference_ids, reference_sizes = np.unique(reference[reference > 0], return_counts=True)
    keep = reference_sizes >= MIN_REFERENCE_POINTS
    dropped = int((~keep).sum())
    sizes = dict(zip(reference_ids[keep].tolist(), reference_sizes[keep].tolist(), strict=True))
    segment_ids, segment_sizes = np.unique(segment[segment > 0], return_counts=True)
    segments = dict(zip(segment_ids.tolist(), segment_sizes.tolist(), strict=True))

    both = (segment > 0) & np.isin(reference, list(sizes))
    pairs, overlaps = np.unique(
        np.column_stack([segment[both], reference[both]]), axis=0, return_counts=True
    )
    candidates = sorted(
        (
            (float(overlap / (segments[int(s)] + sizes[int(r)] - overlap)), int(s), int(r))
            for (s, r), overlap in zip(pairs, overlaps, strict=True)
        ),
        reverse=True,
    )
    best: dict[int, float] = dict.fromkeys(sizes, 0.0)
    matched: dict[int, int] = {}
    used: set[int] = set()
    for iou, s, r in candidates:
        best[r] = max(best[r], iou)
        if iou >= MATCH_IOU and s not in used and r not in matched:
            matched[r] = s
            used.add(s)

    trees = []
    for r in sizes:
        heights = z[reference == r]
        trees.append(
            {
                "tree_id": r,
                "points": sizes[r],
                "extent_m": round(float(heights.max() - heights.min()), 2),
                "best_iou": round(best[r], 4),
                "segment": matched.get(r),
            }
        )
    return {
        "reference_trees": len(sizes),
        "reference_trees_too_sparse": dropped,
        "segments": len(segments),
        "matched": len(matched),
        "trees": trees,
    }


def score_wood_leaf(
    points: np.ndarray, tree_id: np.ndarray, semantic: np.ndarray
) -> list[dict[str, Any]]:
    """Stage 5 alone, on each reference tree, so a bad segmentation cannot blur it."""
    from pipeline.wood_leaf_separation import WOOD as PREDICTED_WOOD
    from pipeline.wood_leaf_separation import segment_wood_leaf

    rows = []
    labelled = (tree_id > 0) & np.isin(semantic, (WOOD, LEAF))
    for r in np.unique(tree_id[labelled]):
        inside = labelled & (tree_id == r)
        if int(inside.sum()) < MIN_WOOD_LEAF_POINTS:
            continue
        truth = semantic[inside] == WOOD
        predicted = np.asarray(segment_wood_leaf(points[inside])) == PREDICTED_WOOD
        rows.append(
            {
                "tree_id": int(r),
                "points": int(inside.sum()),
                "wood_and_wood": int((truth & predicted).sum()),
                "leaf_as_wood": int((~truth & predicted).sum()),
                "wood_as_leaf": int((truth & ~predicted).sum()),
                "leaf_and_leaf": int((~truth & ~predicted).sum()),
            }
        )
    return rows
