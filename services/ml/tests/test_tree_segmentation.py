"""Telling trees apart, on stands where the right answer is known.

The stand tests go through `run_shipped_pipeline`, so they judge whatever method
`process_points` runs. The former method got all of them wrong except the one
with no visible stems: it read only the top surface of the canopy, discarded
treetops near the edge of the scan, and would not accept two treetops closer
than 2.5 m.
"""

from __future__ import annotations

import tracemalloc

import numpy as np
import pytest

from pipeline import plot_eval, tree_segmentation
from pipeline.plot_eval import GROUND, LEAF


def _tree(
    rng: np.random.Generator,
    x: float,
    y: float,
    *,
    height: float,
    crown: float,
    crown_base: float,
    trunk: bool = True,
) -> np.ndarray:
    """A trunk under an ellipsoid of leaves."""
    unit = rng.normal(size=(int(900 * crown**2), 3))
    unit *= rng.uniform(0.6, 1.0, (len(unit), 1)) / np.linalg.norm(unit, axis=1, keepdims=True)
    half = (height - crown_base) / 2
    leaves = unit * [crown, crown, half] + [x, y, crown_base + half]
    if not trunk:
        return leaves
    angle = rng.uniform(0, 2 * np.pi, 1200)
    stem = np.column_stack([
        x + 0.12 * np.cos(angle), y + 0.12 * np.sin(angle), rng.uniform(0.0, crown_base + 1, 1200)
    ])
    return np.vstack([stem, leaves])


def _stand(rng: np.random.Generator, *trees: np.ndarray, size: float = 20.0) -> tuple:
    """Flat ground plus trees: points, the tree each belongs to, and its class."""
    count = int(size**2 * 40)
    ground = np.column_stack([rng.uniform(0, size, (count, 2)), rng.normal(0, 0.02, count)])
    points = np.vstack([ground, *trees])
    tree_id = np.concatenate([np.zeros(count), *(np.full(len(t), i) for i, t in enumerate(trees, 1))])
    return points, tree_id.astype(int), np.where(tree_id > 0, LEAF, GROUND)


def _found(points: np.ndarray, tree_id: np.ndarray, semantic: np.ndarray) -> tuple[int, int]:
    run = plot_eval.run_shipped_pipeline(points)
    score = plot_eval.score_trees(run.segment, tree_id, semantic, points[:, 2])
    return score["matched"], score["segments"]


def test_a_tree_under_a_bigger_crown_is_found():
    rng = np.random.default_rng(0)
    stand = _stand(
        rng,
        _tree(rng, 10, 10, height=20, crown=4, crown_base=11),
        _tree(rng, 12.5, 10, height=7, crown=1.2, crown_base=3),
    )

    assert _found(*stand) == (2, 2)


def test_two_trees_two_metres_apart_are_two_trees():
    rng = np.random.default_rng(1)
    stand = _stand(
        rng,
        _tree(rng, 9, 10, height=15, crown=1.2, crown_base=7),
        _tree(rng, 11, 10, height=14, crown=1.2, crown_base=7),
    )

    assert _found(*stand) == (2, 2)


def test_a_tree_at_the_edge_of_the_scan_is_found():
    rng = np.random.default_rng(2)
    stand = _stand(rng, _tree(rng, 1.5, 1.5, height=12, crown=1.5, crown_base=5), size=12)

    assert _found(*stand) == (1, 1)


def test_one_wide_crown_is_one_tree():
    """Splitting is the easy way to find more trees, and the wrong one."""
    rng = np.random.default_rng(3)
    lobes = [
        _tree(rng, 15 + dx, 15 + dy, height=22 + dz, crown=3.5, crown_base=13, trunk=False)
        for dx, dy, dz in ((3.5, 0, 0), (-3.5, 0, 1), (0, 3.5, 2), (0, -3.5, 0.5))
    ]
    tree = np.vstack([_tree(rng, 15, 15, height=22, crown=3, crown_base=13), *lobes])

    assert _found(*_stand(rng, tree, size=30)) == (1, 1)


def test_crowns_whose_stems_the_scanner_never_saw_are_still_separated():
    rng = np.random.default_rng(4)
    stand = _stand(
        rng,
        _tree(rng, 7, 15, height=18, crown=3, crown_base=12, trunk=False),
        _tree(rng, 16, 15, height=16, crown=3, crown_base=10, trunk=False),
        size=30,
    )

    assert _found(*stand) == (2, 2)


def test_bushes_are_not_trees():
    rng = np.random.default_rng(5)
    bush = _tree(rng, 10, 10, height=2.2, crown=1.5, crown_base=0.1, trunk=False)

    assert not tree_segmentation.segment_trees(_stand(rng, bush)[0]).any()


def test_a_clump_no_path_reaches_is_left_unassigned():
    """scipy marks unreached nodes -9999. Used as an index, that read another
    node's tree, or failed outright in a cloud of fewer than 9,999 nodes."""
    rng = np.random.default_rng(6)
    points, _, _ = _stand(rng, _tree(rng, 10, 10, height=12, crown=1.5, crown_base=5))
    clump = rng.normal([3.0, 3.0, 2.0], 0.05, (40, 3))

    segment = tree_segmentation.segment_trees(np.vstack([points, clump]))

    assert set(segment.tolist()) == {0, 1}
    assert not segment[-40:].any()


def test_tree_numbers_run_from_one_and_ground_has_none():
    rng = np.random.default_rng(7)
    points, tree_id, _ = _stand(
        rng,
        _tree(rng, 5, 5, height=12, crown=1.5, crown_base=5),
        _tree(rng, 14, 14, height=12, crown=1.5, crown_base=5),
    )

    segment = tree_segmentation.segment_trees(points)

    assert segment.dtype == np.int32
    assert set(segment.tolist()) == {0, 1, 2}
    assert not segment[tree_id == 0].any()


def test_the_answer_does_not_depend_on_the_order_of_the_points():
    rng = np.random.default_rng(8)
    points, _, _ = _stand(
        rng,
        _tree(rng, 9, 10, height=15, crown=1.5, crown_base=7),
        _tree(rng, 11.5, 10, height=14, crown=1.5, crown_base=7),
    )
    shuffled = rng.permutation(len(points))

    assert np.array_equal(
        tree_segmentation.segment_trees(points)[shuffled],
        tree_segmentation.segment_trees(points[shuffled]),
    )


def test_map_coordinates_do_not_change_the_answer(monkeypatch):
    """Crowns that touch, and an offset that is not a whole number of cells. Laid
    from the map's origin, the grid stems are looked for on would sit elsewhere."""
    searched = []
    find_stems = tree_segmentation.find_stems
    monkeypatch.setattr(
        tree_segmentation, "find_stems", lambda p: searched.append(p) or find_stems(p)
    )
    rng = np.random.default_rng(10)
    points, _, _ = _stand(
        rng,
        _tree(rng, 9, 10, height=15, crown=1.5, crown_base=7),
        _tree(rng, 11, 10, height=14, crown=1.5, crown_base=7),
    )
    on_the_map = points + np.array([500_000.37, 4_200_000.61, 0.0])

    here = tree_segmentation.segment_trees(points)
    assert set(here.tolist()) == {0, 1, 2}
    assert np.array_equal(here, tree_segmentation.segment_trees(on_the_map))
    assert np.allclose(*searched, rtol=0, atol=1e-6)


@pytest.mark.parametrize(("height", "tops"), [(6.0, 2), (30.0, 1)])
def test_a_tall_tree_is_allowed_a_wider_crown(height, tops):
    """Two rises 2.5 m apart: two small trees, or one big one."""
    x, y = (axis.ravel() for axis in np.meshgrid(np.arange(0, 12, 0.5), np.arange(0, 12, 0.5)))
    away = np.minimum(np.hypot(x - 4, y - 6), np.hypot(x - 6.5, y - 6) + 0.1)
    nodes = np.column_stack([x, y, height - 0.3 * away])

    assert len(tree_segmentation._find_tops(nodes, 3.0)) == tops


def test_the_tallest_trees_still_get_a_wider_crown():
    """Two rises 8 m apart at 85 m: one crown. At 35 m they are two trees."""
    x, y = (axis.ravel() for axis in np.meshgrid(np.arange(0, 24, 0.5), np.arange(0, 24, 0.5)))
    away = np.minimum(np.hypot(x - 8, y - 12), np.hypot(x - 16, y - 12) + 0.1)
    for height, tops in ((85.0, 1), (35.0, 2)):
        nodes = np.column_stack([x, y, height - 0.3 * away])
        assert len(tree_segmentation._find_tops(nodes, 3.0)) == tops


def test_a_flat_layer_far_above_any_tree_is_searched_in_bounded_time(monkeypatch):
    """Zero-height errors and cloud returns make such layers. Each of their points
    was compared with everything inside a tenth of its height."""
    x, y = (axis.ravel() for axis in np.meshgrid(np.arange(60) * 2.0, np.arange(60) * 2.0))
    searched = []

    class Recording(tree_segmentation.cKDTree):
        def query_ball_point(self, x, r, *args, **kwargs):
            searched.append(r)
            return super().query_ball_point(x, r, *args, **kwargs)

    monkeypatch.setattr(tree_segmentation, "cKDTree", Recording)
    tree_segmentation._find_tops(np.column_stack([x, y, np.full(len(x), 1000.0)]), 3.0)

    assert searched and max(searched) <= 11.0


@pytest.mark.parametrize("points", [np.zeros((0, 3)), np.zeros((50, 3)), np.array([[0.0, 0, 9]])])
def test_a_cloud_with_no_trees_has_no_trees(points):
    assert not tree_segmentation.segment_trees(points).any()


def test_points_scattered_over_a_country_cost_no_more_than_points_in_a_plot():
    """The raster this replaced refused such a cloud. Nothing here is sized by
    the map, so there is nothing to refuse."""
    rng = np.random.default_rng(9)
    points = np.column_stack([rng.uniform(0, 1e6, (500, 2)), rng.uniform(0, 30, 500)])

    tracemalloc.start()
    try:
        assert not tree_segmentation.segment_trees(points).any()
        assert tracemalloc.get_traced_memory()[1] < 20 * 2**20
    finally:
        tracemalloc.stop()


def test_points_must_be_xyz():
    with pytest.raises(ValueError, match=r"\(N, 3\)"):
        tree_segmentation.segment_trees(np.zeros((5, 2)))
