"""Step 4: individual tree detection.

`segment_trees` is what the pipeline runs. It finds stems first and lets each
stem claim its crown along the cheapest path through the cloud, so a tree that
stands under another crown can still be found. docs/ml/TREE_DETECTION.md has the
measurements behind every constant here.

`watershed_segmentation` is the earlier method, kept because it is the baseline
the new one is compared with. It reads only the top surface of the canopy.

References:
    Tao et al. 2015, ISPRS J. 110:66-76 - crowns by comparative shortest path
    Roussel et al. 2020, Remote Sens. Environ. 251 - lidR, watershed baseline
"""

from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from skimage.feature import peak_local_max
from skimage.segmentation import watershed

from .canopy_height_model import ChmTransform

# Lengths are in metres. STEM_PROMINENCE is the constant that matters most; the
# rest sit on a plateau where moving them changes little.

#: Stems are looked for between these heights: above grass, below most crowns.
STEM_BAND_M = (0.5, 5.0)
STEM_SLICE_M = 0.25
STEM_RADIUS_M = 0.3
STEM_CELL_M = 0.1
#: Share of the band a stem must fill beyond the densest gap between it and a
#: fuller stem. A bare trunk stands clear of its surroundings; the twigs of one
#: bush do not stand clear of each other.
STEM_PROMINENCE = 0.2

#: The cloud is reduced to one node per occupied cube of this size.
NODE_SIZE_M = 0.2
NEIGHBOURS = 8
#: Trees are taller than wide, so a sideways step costs more than a climb.
SIDEWAYS_STRETCH = 3.0
#: Longest gap a path may jump, after the sideways stretch.
MAX_STEP_M = 3.0

#: A crown that no stem reaches starts from its top: a point with nothing higher
#: within this radius. Taller trees have wider crowns, as far as trees go: a
#: layer of returns 1,000 m up had each point searched against 101 m around it.
TOP_RADIUS_M = 1.0
TOP_RADIUS_PER_HEIGHT = 0.1
TALLEST_TREE_M = 100.0
TOP_NODE_M = 0.5

MIN_TREE_POINTS = 10


def _cells(points: np.ndarray, size: float) -> tuple[np.ndarray, np.ndarray]:
    """Mean position of the points in each occupied cube, and each point's cube."""
    index = np.floor((points - points.min(axis=0)) / size).astype(np.int64)
    # Rank each axis before combining them, so two far-apart points cannot
    # overflow the key and nothing is allocated for the empty space between.
    key = np.zeros(len(points), dtype=np.int64)
    for axis in range(points.shape[1]):
        ranks, rank = np.unique(index[:, axis], return_inverse=True)
        key = np.unique(key, return_inverse=True)[1] * len(ranks) + rank
    _, cell, count = np.unique(key, return_inverse=True, return_counts=True)
    sums = [np.bincount(cell, points[:, axis]) for axis in range(points.shape[1])]
    return np.column_stack(sums) / count[:, None], cell


def _stem_scores(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How much of the stem band is filled above each occupied ground cell, 0-1."""
    low, high = STEM_BAND_M
    band = points[(points[:, 2] >= low) & (points[:, 2] < high)]
    if len(band) == 0:
        return np.zeros((0, 2), dtype=np.int64), np.zeros(0)
    slices = round((high - low) / STEM_SLICE_M)
    which = np.minimum(((band[:, 2] - low) / STEM_SLICE_M).astype(int), slices - 1)
    cells = np.unique(np.floor(band[:, :2] / STEM_CELL_M).astype(np.int64), axis=0)
    centres = (cells + 0.5) * STEM_CELL_M
    score = np.zeros(len(cells))
    for i in range(slices):
        here = band[which == i, :2]
        if len(here):
            distance, _ = cKDTree(here).query(centres, distance_upper_bound=STEM_RADIUS_M)
            score += np.where(np.isfinite(distance), 1 - distance / STEM_RADIUS_M, 0.0)
    return cells, score / slices


def find_stems(points: np.ndarray) -> np.ndarray:
    """Ground positions (M, 2) of stems in a height-normalized cloud.

    Cells are taken from the best filled down. Each starts a stem or joins the
    one beside it; when two stems meet, the lesser survives only if it stood
    STEM_PROMINENCE above the meeting cell. A fixed minimum spacing would have
    to be wrong somewhere: wide enough for a bush, it merges two thin trunks.
    """
    cells, score = _stem_scores(points)
    # Cells this thin cannot link two stems, and there are very many of them.
    usable = np.flatnonzero(score >= STEM_PROMINENCE / 4)
    order = usable[np.argsort(-score[usable], kind="stable")]
    height = score[order].tolist()
    position = [(x, y) for x, y in cells[order].tolist()]
    index = {cell: i for i, cell in enumerate(position)}
    near = [(dx, dy) for dx in range(-2, 3) for dy in range(-2, 3) if dx or dy]
    owner: list[int] = []
    stems: list[int] = []

    def peak_of(i: int) -> int:
        while owner[i] != i:
            owner[i] = owner[owner[i]]
            i = owner[i]
        return i

    for i, (x, y) in enumerate(position):
        beside = (index.get((x + dx, y + dy), i) for dx, dy in near)
        peaks = sorted({peak_of(j) for j in beside if j < i})
        owner.append(peaks[0] if peaks else i)
        for lesser in peaks[1:]:
            if height[lesser] - height[i] >= STEM_PROMINENCE:
                stems.append(lesser)
            owner[lesser] = peaks[0]
    stems += [i for i in range(len(owner)) if owner[i] == i and height[i] >= STEM_PROMINENCE]
    return (cells[order[sorted(stems)]] + 0.5) * STEM_CELL_M


def _find_tops(nodes: np.ndarray, min_height: float) -> np.ndarray:
    """Positions (M, 3) with nothing higher inside a radius that grows with height."""
    coarse, _ = _cells(nodes, TOP_NODE_M)
    tree = cKDTree(coarse)
    z = coarse[:, 2]
    radius = TOP_RADIUS_M + TOP_RADIUS_PER_HEIGHT * np.minimum(z, TALLEST_TREE_M)
    distance, near = tree.query(coarse, k=np.arange(1, min(16, len(coarse)) + 1))
    beaten = ((z[near] > z[:, None]) & (distance <= radius[:, None])).any(axis=1)
    tops = [
        i
        for i in np.flatnonzero(~beaten & (z >= min_height))
        if z[tree.query_ball_point(coarse[i], radius[i])].max() <= z[i]
    ]
    return coarse[tops]


def _path_graph(nodes: np.ndarray) -> csr_matrix:
    """Cost of stepping between neighbouring nodes; a long jump costs its square."""
    n = len(nodes)
    stretched = nodes * [SIDEWAYS_STRETCH, SIDEWAYS_STRETCH, 1.0]
    distance, near = cKDTree(stretched).query(
        stretched, k=np.arange(2, NEIGHBOURS + 2), distance_upper_bound=MAX_STEP_M
    )
    start, slot = np.nonzero(np.isfinite(distance))
    cost = distance[start, slot] ** 2
    graph = csr_matrix((cost, (start, near[start, slot])), shape=(n, n))
    return graph.maximum(graph.T)


def _claim(graph: csr_matrix, seeds: np.ndarray, labels: np.ndarray) -> np.ndarray:
    """Give every node the label of the seed with the cheapest path to it."""
    _, _, source = dijkstra(graph, indices=seeds, min_only=True, return_predecessors=True)
    by_node = np.zeros(graph.shape[0], dtype=np.int64)
    by_node[seeds] = labels
    reached = source >= 0  # scipy marks the rest -9999, which is not an index
    claimed = np.zeros(graph.shape[0], dtype=np.int64)
    claimed[reached] = by_node[source[reached]]
    return claimed


def segment_trees(
    normalized_points: np.ndarray,
    *,
    min_height: float = 0.2,
    min_tree_height: float = 3.0,
) -> np.ndarray:
    """Give every point of a plot the number of the tree it belongs to.

    Args:
        normalized_points: (N, 3) XYZ where Z is height above ground.
        min_height: Points below this height are left unassigned.
        min_tree_height: Shorter things are not reported as trees.

    Returns:
        (N,) int32 tree numbers from 1, 0 where a point belongs to no tree.
    """
    if normalized_points.ndim != 2 or normalized_points.shape[1] != 3:
        raise ValueError(f"Expected (N, 3) array, got shape {normalized_points.shape}")
    out = np.zeros(len(normalized_points), dtype=np.int32)
    above = normalized_points[:, 2] >= min_height
    points = normalized_points[above]
    if len(points) == 0:
        return out
    # Grids start at the cloud's own corner, so map coordinates change nothing.
    points = points - [points[:, 0].min(), points[:, 1].min(), 0.0]

    nodes, node_of = _cells(points, NODE_SIZE_M)
    graph = _path_graph(nodes)
    labels = np.zeros(len(nodes), dtype=np.int64)

    stems = find_stems(points)
    if len(stems):
        distance, stem = cKDTree(stems).query(nodes[:, :2])
        in_band = (nodes[:, 2] >= STEM_BAND_M[0]) & (nodes[:, 2] < STEM_BAND_M[1])
        seeds = np.flatnonzero((distance <= STEM_RADIUS_M) & in_band)
        if len(seeds):
            labels = _claim(graph, seeds, stem[seeds] + 1)

    # Seen from the air, a closed canopy can hide every stem beneath it. Crowns
    # no stem is connected to are separated by their tops instead.
    tops = _find_tops(nodes, min_tree_height)
    if len(tops):
        distance, top = cKDTree(tops).query(nodes)
        seeds = np.flatnonzero((distance <= TOP_RADIUS_M) & (labels == 0))
        if len(seeds):
            crowns = _claim(graph, seeds, top[seeds] + 1 + len(stems))
            labels = np.where(labels == 0, crowns, labels)

    tree = labels[node_of]
    size = np.bincount(tree)
    top_z = np.zeros(len(size))
    np.maximum.at(top_z, tree, points[:, 2])
    real = (size >= MIN_TREE_POINTS) & (top_z >= min_tree_height)
    real[0] = False
    number = np.where(real, np.cumsum(real), 0)
    out[above] = number[tree]
    return out


def watershed_segmentation(
    chm: np.ndarray,
    *,
    min_height: float = 4.0,
    min_distance: int = 3,
) -> np.ndarray:
    """Run watershed on a Canopy Height Model.

    Args:
        chm: 2D array of canopy heights (NaN where empty)
        min_height: Minimum tree height (meters) — pixels below are ignored
        min_distance: Min distance between treetops in pixels

    Returns:
        (H, W) int32 array with tree IDs (0 = no tree, 1..N = tree)
    """
    if chm.ndim != 2:
        raise ValueError(f"Expected 2D CHM, got shape {chm.shape}")

    chm_clean = np.where(np.isnan(chm), 0.0, chm).astype(np.float32)
    mask = chm_clean >= min_height
    if not mask.any():
        return np.zeros_like(chm_clean, dtype=np.int32)

    coords = peak_local_max(
        chm_clean,
        min_distance=min_distance,
        threshold_abs=min_height,
        labels=mask.astype(np.int32),
    )
    if len(coords) == 0:
        return np.zeros_like(chm_clean, dtype=np.int32)

    markers = np.zeros_like(chm_clean, dtype=np.int32)
    for i, (r, c) in enumerate(coords, start=1):
        markers[r, c] = i

    # Watershed on the negative CHM (treats peaks as basins)
    labels = watershed(-chm_clean, markers=markers, mask=mask)
    return labels.astype(np.int32)


def detect_trees(
    chm: np.ndarray,
    *,
    min_height: float = 4.0,
    min_distance: int = 3,
) -> np.ndarray:
    """Alias kept for orchestrator backward compatibility."""
    return watershed_segmentation(
        chm, min_height=min_height, min_distance=min_distance
    )


def assign_points_to_trees(
    normalized_points: np.ndarray,
    tree_labels_2d: np.ndarray,
    transform: ChmTransform,
    *,
    min_height: float = 1.5,
) -> np.ndarray:
    """Assign each non-ground point to a tree ID by XY lookup.

    Args:
        normalized_points: (N, 3) XYZ where Z is height-above-ground
        tree_labels_2d: (H, W) tree IDs from watershed_segmentation
        transform: ChmTransform from compute_chm_array
        min_height: Below this Z (m), the point is treated as unassigned (ground/shrub)

    Returns:
        (N,) int32 array of tree IDs (0 = unassigned)
    """
    out = np.zeros(len(normalized_points), dtype=np.int32)
    x = normalized_points[:, 0]
    y = normalized_points[:, 1]
    z = normalized_points[:, 2]

    row, col = transform.world_to_pixel(x, y)
    in_bounds = (
        (row >= 0)
        & (row < transform.n_rows)
        & (col >= 0)
        & (col < transform.n_cols)
        & (z >= min_height)
    )
    rows_in = row[in_bounds]
    cols_in = col[in_bounds]
    out[in_bounds] = tree_labels_2d[rows_in, cols_in]
    return out


def extract_tree_points(
    points: np.ndarray,
    tree_ids: np.ndarray,
) -> dict[int, np.ndarray]:
    """Group a point cloud into a dict of per-tree arrays.

    Args:
        points: (N, 3) full point cloud (normalized)
        tree_ids: (N,) tree IDs from assign_points_to_trees

    Returns:
        Dict mapping tree_id → (Nk, 3) array (excluding tree_id == 0).
    """
    result: dict[int, np.ndarray] = {}
    unique_ids = np.unique(tree_ids)
    for tid in unique_ids:
        if tid == 0:
            continue
        result[int(tid)] = points[tree_ids == tid]
    return result
