"""The scorer for real plots, checked on plots whose answer is known."""

from __future__ import annotations

import numpy as np
import pytest

from pipeline import plot_eval
from pipeline.plot_eval import GROUND, LEAF, WOOD


def _labels(*blocks: tuple[int, int, int, int]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Blocks of (points, predicted segment, reference tree, semantic label)."""
    segment = np.concatenate([np.full(n, s) for n, s, _, _ in blocks])
    tree = np.concatenate([np.full(n, t) for n, _, t, _ in blocks])
    semantic = np.concatenate([np.full(n, c) for n, _, _, c in blocks])
    return segment, tree, semantic


def _score(*blocks: tuple[int, int, int, int]) -> dict:
    segment, tree, semantic = _labels(*blocks)
    return plot_eval.score_trees(segment, tree, semantic, np.arange(len(segment), dtype=float))


def test_a_perfect_segmentation_finds_every_tree():
    result = _score((100, 1, 7, LEAF), (80, 2, 9, WOOD), (50, 0, 0, GROUND))

    assert (result["matched"], result["segments"], result["reference_trees"]) == (2, 2, 2)


def test_two_trees_merged_into_one_segment_count_as_at_most_one():
    result = _score((100, 1, 7, LEAF), (90, 1, 9, LEAF))

    assert result["matched"] == 1
    assert {t["tree_id"]: t["segment"] for t in result["trees"]} == {7: 1, 9: None}


def test_one_tree_split_in_two_is_matched_once():
    result = _score((60, 1, 7, LEAF), (40, 2, 7, LEAF))

    assert result["matched"] == 1
    assert result["segments"] == 2


def test_exactly_half_overlap_is_a_match_and_less_is_not():
    half = _score((50, 1, 7, LEAF), (50, 0, 7, LEAF))
    under = _score((49, 1, 7, LEAF), (51, 0, 7, LEAF))

    assert (half["matched"], under["matched"]) == (1, 0)


def test_two_halves_of_one_tree_are_one_match_and_one_false_detection():
    """Both overlap it by exactly half. Counting both would find two trees in one."""
    result = _score((50, 1, 7, LEAF), (50, 2, 7, LEAF))

    assert (result["matched"], result["segments"], result["reference_trees"]) == (1, 2, 1)


def test_two_equal_trees_in_one_segment_are_one_match():
    """The same tie the other way round: the segment overlaps each by half."""
    assert _score((50, 1, 7, LEAF), (50, 1, 9, LEAF))["matched"] == 1


def test_unlabelled_points_cost_a_segment_nothing():
    """The pipeline sees them, as it would in an upload, but nobody knows the
    right answer for them."""
    result = _score((100, 1, 7, LEAF), (500, 1, 0, 0))

    assert result["trees"][0]["best_iou"] == 1.0


def test_a_segment_of_only_unlabelled_points_is_not_a_false_detection():
    assert _score((100, 1, 7, LEAF), (500, 2, 0, 0))["segments"] == 1


def test_a_reference_tree_the_sample_barely_touched_is_counted_apart():
    result = _score((100, 1, 7, LEAF), (9, 2, 9, LEAF))

    assert result["reference_trees"] == 1
    assert result["reference_trees_too_sparse"] == 1


def test_ground_counts_ignore_unlabelled_points():
    predicted = np.array([True, True, False, False, True])
    semantic = np.array([GROUND, LEAF, GROUND, WOOD, 0])

    assert plot_eval.score_ground(predicted, semantic) == {"tp": 1, "fp": 1, "fn": 1}


def test_a_plot_is_thinned_exactly_as_an_upload_is(tmp_path):
    """Scores on a different sample would describe a different product."""
    pytest.importorskip("open3d")
    from pipeline.field_eval import load_point_cloud

    rng = np.random.default_rng(3)
    layout = [("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("semantic_seg", "<i4"), ("treeID", "<i4")]
    table = np.zeros(500, dtype=layout)
    for axis in "xyz":
        table[axis] = rng.uniform(0, 20, 500)
    table["treeID"] = np.arange(500)
    header = (
        "ply\nformat binary_little_endian 1.0\nelement vertex 500\n"
        "property float x\nproperty float y\nproperty float z\n"
        "property int semantic_seg\nproperty int treeID\nend_header\n"
    )
    path = tmp_path / "plot.ply"
    path.write_bytes(header.encode("ascii") + table.tobytes())

    plot = plot_eval.read_labelled_plot(path, max_points=120)

    assert np.array_equal(plot.points, load_point_cloud(path, max_points=120))
    assert np.array_equal(plot.points[:, 0], table["x"][plot.tree_id].astype(float))
    assert plot.source_points == 500


def test_the_recorded_answers_are_the_ones_the_product_computed():
    from pipeline.main import process_points
    from pipeline.synthetic import generate_synthetic_plot

    points = np.asarray(generate_synthetic_plot(n_trees=3, seed=42)[0], dtype=float)
    run = plot_eval.run_shipped_pipeline(points)
    result = process_points(points)

    assert run.ground.shape == run.segment.shape == (len(points),)
    assert run.reported == {tree.tree_id: tree.dbh_cm for tree in result.trees}
    assert set(np.unique(run.segment)) - {0} == set(run.reported) | set(run.excluded)
