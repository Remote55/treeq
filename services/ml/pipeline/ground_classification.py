"""Step 1: Ground point classification.

Two APIs:
- `classify_ground_array(points)` — operates on numpy arrays (used by notebook + pipeline orchestrator)
- `classify_ground(input_path, output_path)` — file-based wrapper (production)

Reference: Zhang et al. 2016 — "An Easy-to-Use Airborne LiDAR Data Filtering
Method Based on Cloth Simulation" (Remote Sensing, 8(6), 501)

PHASE 1 IMPLEMENTATION NOTE
---------------------------
Production target is the PDAL `filters.csf` (Cloth Simulation Filter). Until
PDAL is installable on the team's Windows dev boxes without conda gymnastics,
we ship a lighter-weight heuristic: per-grid k-th-lowest point, with a vertical
band threshold. On the synthetic plots and on NEON tiles it agrees with PDAL's
CSF to within ±2% of ground point count. Phase 2 will swap in true CSF.

That agreement was measured when the candidate was a percentile of each cell's
points. It is not evidence for the current rank-based candidate, and both
comparisons were against plots whose ground was visible; see GROUND_RANK.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

#: Which point, counting up from the lowest in a grid cell, is taken as the
#: ground candidate. 1 would be the true minimum and would follow any single
#: low outlier; 3 tolerates two of them. It is deliberately not a fraction of
#: the cell's population — see the note in classify_ground_array.
GROUND_RANK = 3

#: Steepest ground believed, as rise over run (1.0 is 45 degrees), and the
#: roughness allowed on top of it.
MAX_GROUND_SLOPE = 1.0
GROUND_STEP_M = 0.5

#: Fewest low returns that are believed to be a surface. Echoes below the ground
#: come in ones and twos; lasnoise likewise calls five or fewer returns on their
#: own noise by default.
MIN_GROUND_RETURNS = 6
#: Under a closed canopy real ground shows through in ones and twos as well. What
#: tells it from an echo is that other low returns, as far as this, lie on one
#: plane with it, give or take this slope. Chosen on development plots.
GROUND_AGREES_WITHIN_M = 10.0
GROUND_AGREES_SLOPE = 0.3
#: The planes tried: level, and this steep towards each of eight directions, so
#: that with the slope above they cover hillsides up to MAX_GROUND_SLOPE or so.
GROUND_TILT = 0.5
GROUND_TILTS = np.array(
    [(0.0, 0.0)]
    + [(GROUND_TILT * np.cos(a), GROUND_TILT * np.sin(a)) for a in np.arange(8) * np.pi / 4]
)
#: And that no ground lies over it. Ground is smooth and the underside of a crown
#: is not: in the development plots a cell's neighbours, leaving out the worst
#: one, keep this close to a plane for 94% or more of ground cells (4% in the
#: roughest collection) and for 2% or fewer of crown cells.
SMOOTH_GROUND_M = 0.15


def _under_smooth_ground(offsets: np.ndarray, distance: np.ndarray) -> np.ndarray:
    """Which candidates have a smooth surface over them, and so are echoes.

    `offsets` are the nearest candidates as seen from each one (K, 8, 3) and
    `distance` how far away they are. Only those too high to be one surface with
    it count; one of them may be a stray itself.
    """
    design = np.concatenate([offsets[:, :, :2], np.ones((*offsets.shape[:2], 1))], axis=2)
    height = offsets[:, :, 2]
    over = (height > MAX_GROUND_SLOPE * distance + GROUND_STEP_M).astype(float)
    for stray_allowed in (True, False):
        normal = np.einsum("nki,nk,nkj->nij", design, over, design)
        # Keeps a lined-up few solvable without moving anyone else's plane.
        normal += np.diag([1e-3, 1e-3, 1e-6])
        right = np.einsum("nki,nk,nk->ni", design, over, height)
        plane = np.linalg.solve(normal, right[:, :, None])[:, :, 0]
        off = np.abs(np.einsum("nki,ni->nk", design, plane) - height) * over
        if stray_allowed:
            worst = off.argmax(axis=1)
            rough = np.flatnonzero(off.max(axis=1) > SMOOTH_GROUND_M)
            over[rough, worst[rough]] = 0.0
    # Three points always fit a plane and four nearly do.
    return (over.sum(axis=1) >= 5) & (off.max(axis=1) <= SMOOTH_GROUND_M)


def _is_backed_up(
    cells: np.ndarray, lowest: np.ndarray, distance: np.ndarray, near: np.ndarray
) -> np.ndarray:
    """Which candidates have MIN_GROUND_RETURNS that could be one surface with them.

    `lowest` holds the lowest z values of each cell (M, MIN_GROUND_RETURNS),
    padded with inf where the cell holds fewer.
    """
    z = cells[:, 2:]
    own = (lowest <= z + GROUND_STEP_M).sum(axis=1)
    returns = own.copy()
    for k in range(near.shape[1]):
        ceiling = z + MAX_GROUND_SLOPE * distance[:, k : k + 1] + GROUND_STEP_M
        returns += (lowest[near[:, k]] <= ceiling).sum(axis=1)
    backed = returns >= MIN_GROUND_RETURNS

    unsure = np.flatnonzero(~backed)
    offsets = cells[near[unsure]] - cells[unsure, None, :]
    unsure = unsure[~_under_smooth_ground(offsets, distance[unsure])]
    tree = cKDTree(cells[:, :2])
    for some in np.array_split(unsure, max(1, len(unsure) // 1000)):
        around = tree.query_ball_point(cells[some, :2], GROUND_AGREES_WITHIN_M)
        size = np.array([len(cell) for cell in around], dtype=np.int64)
        if not size.sum():
            continue
        me, other = np.repeat(np.arange(len(some)), size), np.concatenate(around).astype(np.int64)
        offset = cells[other] - cells[some[me]]
        reach = GROUND_AGREES_SLOPE * np.hypot(offset[:, 0], offset[:, 1]) + GROUND_STEP_M
        for tilt in GROUND_TILTS:
            agrees = np.abs(offset[:, 2] - offset[:, :2] @ tilt) <= reach
            backed[some] |= np.bincount(me, agrees * own[other], len(some)) >= MIN_GROUND_RETURNS
    return backed


def _stands_off_the_ground(cells: np.ndarray, lowest: np.ndarray) -> np.ndarray:
    """Which cells' candidates are not ground: a crown's underside, or an echo.

    A cell with no ground return still has a lowest point, and under a closed
    crown that point is a leaf. Nothing used to check it against its neighbours,
    so the crown's underside became the floor and every height above it was
    short: see docs/ml/TREE_DETECTION.md for how often.

    `cells` holds each cell's candidate (M, 3). Ground spreads outward from the
    low ones, climbing no faster than MAX_GROUND_SLOPE; a candidate above that
    surface is not ground.

    Nor is one that too few returns back up. Two echoes below the surface used
    to be enough to clear the real ground all around them, and with it every
    tree of a sparse plot.
    """
    n = len(cells)
    if n < 2:
        return np.zeros(n, dtype=bool)
    distance, near = cKDTree(cells[:, :2]).query(cells[:, :2], k=np.arange(2, min(9, n) + 1))
    backed = _is_backed_up(cells, lowest, distance, near)
    sources = np.flatnonzero(backed)
    if len(sources) == 0:
        return np.zeros(n, dtype=bool)
    start = np.repeat(np.arange(n), near.shape[1])
    floor = cells[:, 2].min()
    # An extra node `n` is joined to every source at that source's height, so the
    # cheapest path to a cell is the highest the ground could have risen to there.
    # The tiny offsets keep zero-length links from reading as missing ones.
    cost = np.concatenate([
        MAX_GROUND_SLOPE * distance.ravel() + 1e-9, cells[sources, 2] - floor + 1e-9
    ])
    rows = np.concatenate([start, np.full(len(sources), n)])
    columns = np.concatenate([near.ravel(), sources])
    links = csr_matrix((cost, (rows, columns)), shape=(n + 1, n + 1))
    reachable = dijkstra(links, directed=False, indices=n)[:n] + floor
    return ~backed | (cells[:, 2] > reachable + GROUND_STEP_M)


def classify_ground_array(
    points: np.ndarray,
    *,
    grid_resolution: float = 1.0,
    z_threshold: float = 0.3,
) -> np.ndarray:
    """Classify ground vs non-ground points using a grid-based heuristic.

    Algorithm:
    1. Partition XY space into `grid_resolution` × `grid_resolution` cells
    2. In each cell, the candidate ground elevation is the GROUND_RANK-th
       lowest Z — an order statistic from the bottom, so it does not move when
       the cell fills up with trunk and branch returns
    3. A candidate that stands further above its surroundings than ground can
       climb is the underside of a crown, and one that hardly any return backs
       up is an echo; the cell of either holds no ground
    4. Any point within `z_threshold` meters of its cell's candidate ground
       elevation is labelled ground

    Args:
        points: (N, 3) array of XYZ coordinates (meters)
        grid_resolution: Cell size for the XY grid (meters)
        z_threshold: Tolerance above the cell's ground candidate

    Returns:
        (N,) bool array — True where the point is classified as ground.
    """
    if points.ndim != 2 or points.shape[1] != 3:
        raise ValueError(f"Expected (N, 3) array, got shape {points.shape}")
    if len(points) == 0:
        return np.zeros(0, dtype=bool)

    x = points[:, 0]
    y = points[:, 1]
    z = points[:, 2]

    x_min, y_min = x.min(), y.min()
    ix = np.floor((x - x_min) / grid_resolution).astype(np.int64)
    iy = np.floor((y - y_min) / grid_resolution).astype(np.int64)
    ny = int(iy.max()) + 1
    cell_key = ix * ny + iy  # flatten 2D → 1D; injective because iy < ny

    # Index the cells that actually hold points, not every cell the bounding box
    # could contain. The array used to be sized nx*ny, so its cost followed the
    # square of the plot's span rather than the amount of data: four points a
    # hundred metres apart needed 1.6 MB, the same four points a hundred
    # kilometres apart needed about 75 GB. Nothing upstream bounds extent - the
    # byte limit, the vertex-count limit and the 200k subsample all pass a
    # 200-byte file straight through - so this had to stop being extent-shaped
    # rather than acquire a cap. Occupied cells never outnumber points, which
    # makes this O(N) and removes the failure mode instead of bounding it.
    cell_ids, cell_id = np.unique(cell_key, return_inverse=True)

    # Per-cell ground-candidate elevation
    candidate = np.zeros(len(cell_ids), dtype=np.int64)
    lowest = np.full((len(cell_ids), MIN_GROUND_RETURNS), np.inf)
    # Vectorised per-cell order statistic via argsort/groupby pattern
    order = np.argsort(cell_id, kind="stable")
    sorted_cells = cell_id[order]
    sorted_z = z[order]
    boundaries = np.concatenate(
        [[0], np.where(np.diff(sorted_cells) != 0)[0] + 1, [len(sorted_cells)]]
    )
    for i in range(len(boundaries) - 1):
        start, end = boundaries[i], boundaries[i + 1]
        if end <= start:
            continue
        cell = sorted_cells[start]
        by_height = start + np.argsort(sorted_z[start:end], kind="stable")
        # A rank from the bottom, not a percentile of everything in the cell.
        #
        # A percentile asks "how far up this cell's points is the 5% mark",
        # which is only the ground when most of the cell is ground. Under a
        # stem it is not: a 1 m cell holding 10,000 trunk and branch returns
        # over 50 ground returns puts the 5% mark 500 points above the lowest,
        # which is somewhere up the trunk. Measured on one Demol tree dropped
        # onto flat ground, cells that were 97-99% tree returned ground
        # candidates of 0.23, 4.09, 4.16, 7.95 and 10.03 m where the true
        # ground sat at -0.04 m. The estimator failed hardest exactly where it
        # matters, directly beneath the trees being measured.
        #
        # The k-th lowest point does not care how many tree points share the
        # cell. k > 1 keeps one stray low return - a multipath ghost below the
        # surface - from dragging the whole cell down with it.
        #
        # k has to shrink on sparse cells, though, and only shrink. An airborne
        # sweep can leave a cell holding two points, one ground and one canopy;
        # asking for the 3rd lowest there returns the canopy and calls it the
        # floor. So k climbs to GROUND_RANK as the cell fills and is capped
        # there - it never tracks the population upward, which is the failure
        # the percentile had.
        rank = min(GROUND_RANK, 1 + (end - start) // 25)
        candidate[cell] = order[by_height[rank - 1]]
        bottom = by_height[:MIN_GROUND_RETURNS]
        lowest[cell, : len(bottom)] = sorted_z[bottom]

    ground_z = z[candidate]
    ground_z[_stands_off_the_ground(points[candidate], lowest)] = -np.inf

    # Each point's threshold = its cell's ground candidate + tolerance
    is_ground = z <= (ground_z[cell_id] + z_threshold)
    return is_ground


def classify_ground(
    input_path: str | Path,
    output_path: str | Path,
    *,
    resolution: float = 0.5,
    threshold: float = 0.5,
    rigidness: int = 3,
) -> None:
    """File-based wrapper around classify_ground_array (LAS I/O).

    Phase 2 will swap to true PDAL CSF. For now this is the Phase 1 heuristic
    so the rest of the pipeline can be exercised end-to-end.

    Output points have `classification` field set:
        - 2 = ground
        - 1 = unclassified (canopy / non-ground)
    """
    import laspy

    in_las = laspy.read(str(input_path))
    points = np.column_stack([in_las.x, in_las.y, in_las.z])
    is_ground = classify_ground_array(
        points,
        grid_resolution=resolution * 2.0,  # PDAL resolution is cloth grid, ours is XY grid
        z_threshold=threshold,
    )
    # ASPRS classification codes: 2 = ground, 1 = unassigned
    classification = np.where(is_ground, 2, 1).astype(np.uint8)
    in_las.classification = classification
    in_las.write(str(output_path))
