"""Ground classification: correctness, and cost that follows the data.

This module had no test file. It also had a defect that only a test shaped
around cost would catch: the per-cell array was sized from the XY *extent* of
the cloud rather than from the number of points, so four points a hundred
kilometres apart asked for tens of gigabytes while four points a hundred metres
apart asked for under two. Every guard upstream bounds bytes, vertex count or a
200k subsample - none of them bounds extent, so a 200-byte file could take the
machine down.
"""

from __future__ import annotations

import tracemalloc

import numpy as np
import pytest

from pipeline.ground_classification import classify_ground_array


def _flat_plot(span: float, *, n: int = 400, seed: int = 0) -> np.ndarray:
    """A flat ground sheet of `n` points spread over `span` metres."""
    rng = np.random.default_rng(seed)
    xy = rng.uniform(0.0, span, size=(n, 2))
    z = rng.normal(0.0, 0.02, size=n)
    return np.column_stack([xy, z])


def _peak_mb(points: np.ndarray) -> float:
    tracemalloc.start()
    try:
        classify_ground_array(points)
        return tracemalloc.get_traced_memory()[1] / 1048576
    finally:
        tracemalloc.stop()


class TestCost:
    def test_memory_follows_point_count_not_map_extent(self) -> None:
        """Same four points, three plot sizes, comparable cost.

        Before the fix this ran 1.6 MB / 7.7 MB / 68.7 MB for spans of 100 m,
        1 km and 3 km - a 43x spread for identical input - and kept climbing
        with the square of the span.
        """
        corners = [
            np.array([[0, 0, 0], [s, 0, 0], [0, s, 0], [s, s, 1]], dtype=np.float64)
            for s in (100.0, 1_000.0, 10_000.0)
        ]
        peaks = [_peak_mb(c) for c in corners]

        assert max(peaks) < 5.0, f"peaks grew with extent: {peaks}"

    def test_a_tiny_file_spanning_a_country_does_not_allocate_a_country(self) -> None:
        """The reported attack: a handful of points 100 km apart.

        The old grid wanted 1e10 cells - about 75 GB for one float64 array -
        from a file of a few hundred bytes.
        """
        points = np.array(
            [[0.0, 0.0, 0.0], [1e5, 0.0, 0.0], [0.0, 1e5, 0.0], [1e5, 1e5, 1.0]],
            dtype=np.float64,
        )

        assert _peak_mb(points) < 5.0


class TestCorrectness:
    def test_finds_the_ground_sheet(self) -> None:
        ground = _flat_plot(30.0, n=500)
        canopy = ground.copy()
        canopy[:, 2] += 8.0
        points = np.vstack([ground, canopy])

        is_ground = classify_ground_array(points)

        assert is_ground[: len(ground)].all()
        assert not is_ground[len(ground) :].any()

    def test_follows_a_slope_rather_than_one_global_height(self) -> None:
        """A cell-local datum is the whole point: on sloping ground a single
        global minimum would call the uphill end canopy."""
        rng = np.random.default_rng(1)
        xy = rng.uniform(0.0, 40.0, size=(600, 2))
        ground = np.column_stack([xy, xy[:, 0] * 0.25])  # 25% slope
        canopy = ground.copy()
        canopy[:, 2] += 9.0

        is_ground = classify_ground_array(np.vstack([ground, canopy]))

        assert is_ground[:600].mean() > 0.95
        assert is_ground[600:].mean() < 0.05

    def test_result_does_not_move_when_the_survey_is_translated(self) -> None:
        """Shifting a plot to real-world coordinates must not change which
        points are ground - the grid is anchored to the cloud's own minimum."""
        # RUF005 is suppressed on both lines below: each `+` is a numpy
        # broadcast of a shape-(3,) offset over an (N, 3) array, not list
        # concatenation. The suggested `[*array, 0, 0, 7.0]` would build a list
        # of N+3 items instead.
        points = np.vstack([_flat_plot(30.0), _flat_plot(30.0) + [0, 0, 7.0]])  # noqa: RUF005
        shifted = points + [500_000.0, 4_200_000.0, 0.0]  # noqa: RUF005 — UTM-scale offset

        assert np.array_equal(
            classify_ground_array(points), classify_ground_array(shifted)
        )

    @pytest.mark.parametrize("n", [0, 1, 2])
    def test_handles_clouds_too_small_to_form_a_grid(self, n: int) -> None:
        points = np.zeros((n, 3), dtype=np.float64)

        result = classify_ground_array(points)

        assert result.shape == (n,)
        assert result.dtype == bool

    def test_rejects_input_that_is_not_xyz(self) -> None:
        with pytest.raises(ValueError):
            classify_ground_array(np.zeros((5, 2)))


class TestCrownsAreNotGround:
    """A cell with no ground return still has a lowest point.

    Under a closed crown that point is a leaf, and it used to be called ground
    whatever its neighbours said, so the crown above it measured a metre or two
    tall and no tree was found there.
    """

    def _under_a_crown(self, slope: float) -> tuple[np.ndarray, np.ndarray]:
        """Ground everywhere except beneath a crown 8 m wide, 12 m up."""
        rng = np.random.default_rng(11)
        xy = rng.uniform(0.0, 30.0, size=(6_000, 2))
        open_sky = np.linalg.norm(xy - 15.0, axis=1) > 4.0
        ground = np.column_stack([xy[open_sky], xy[open_sky, 0] * slope])
        crown_xy = 15.0 + rng.uniform(-4.0, 4.0, size=(3_000, 2))
        crown = np.column_stack([
            crown_xy, crown_xy[:, 0] * slope + rng.uniform(12.0, 20.0, len(crown_xy))
        ])
        return ground, crown

    @pytest.mark.parametrize("slope", [0.0, 0.25])
    def test_the_underside_of_a_crown_is_not_ground(self, slope: float) -> None:
        ground, crown = self._under_a_crown(slope)

        is_ground = classify_ground_array(np.vstack([ground, crown]))

        assert not is_ground[len(ground) :].any()
        assert is_ground[: len(ground)].mean() > 0.95

    def test_a_hillside_is_still_ground(self) -> None:
        """The steepest slope believed is 45 degrees; 39 must lose nothing."""
        ground = _flat_plot(30.0, n=6_000)
        ground[:, 2] += 0.8 * ground[:, 0]
        level = _flat_plot(30.0, n=6_000)

        on_the_hill = classify_ground_array(ground)

        # The 0.3 m band is thin against 0.8 m of rise across one cell, so part
        # of every cell falls outside it, here as before the filter existed.
        cells = np.floor(ground[:, :2] - ground[:, :2].min(axis=0)).astype(int)
        with_ground = {tuple(c) for c in cells[on_the_hill].tolist()}
        assert with_ground == {tuple(c) for c in cells.tolist()}
        assert classify_ground_array(level).mean() > 0.99

    @pytest.mark.parametrize("depth", [4.0, 7.0, 30.0])
    @pytest.mark.parametrize("echoes", [1, 2, 5])
    @pytest.mark.parametrize("per_cell", [1, 10])
    def test_echoes_below_the_ground_do_not_clear_it(self, per_cell, echoes, depth) -> None:
        """In a sparse cell nothing outvotes them."""
        x, y = np.meshgrid(np.arange(20) + 0.5, np.arange(20) + 0.5)
        ground = np.tile(np.column_stack([x.ravel(), y.ravel(), np.zeros(400)]), (per_cell, 1))
        below = np.column_stack([10.5 + 0.05 * np.arange(echoes), np.full((echoes, 1), 10.5)])
        below = np.column_stack([below, -depth - 0.05 * np.arange(echoes)])

        is_ground = classify_ground_array(np.vstack([ground, below]))

        # Only the cell they fell in may go without ground of its own.
        elsewhere = (ground[:, 0] != 10.5) | (ground[:, 1] != 10.5)
        assert is_ground[: len(ground)][elsewhere].all()
        assert not is_ground[len(ground) :].any()

    def test_a_shallow_echo_still_clears_the_cells_beside_it_and_no_more(self) -> None:
        """Known limit: 3 m down could be a hollow, so distant ground vouches for it."""
        x, y = np.meshgrid(np.arange(30) + 0.5, np.arange(30) + 0.5)
        ground = np.column_stack([x.ravel(), y.ravel(), np.zeros(900)])
        echo = np.array([[15.5, 15.5, -3.0], [15.6, 15.5, -3.0]])

        is_ground = classify_ground_array(np.vstack([ground, echo]))[:900]

        lost = np.hypot(*(ground[~is_ground, :2] - 15.5).T)
        assert 0 < len(lost) < 25 and lost.max() < 3.0

    def test_ground_seen_through_gaps_in_a_closed_canopy_is_ground(self) -> None:
        """One return here and there, 12 m below everything around it: near by it
        looks like an echo. Dropping these lost 25 of the 64 trees found in the
        tropical development plot."""
        rng = np.random.default_rng(12)
        x, y = np.meshgrid(np.arange(1, 30, 4) + 0.5, np.arange(1, 30, 4) + 0.5)
        ground = np.column_stack([x.ravel(), y.ravel(), 0.1 * x.ravel()])
        canopy_xy = rng.uniform(0, 30, (12_000, 2))
        canopy = np.column_stack([canopy_xy, rng.uniform(12, 20, 12_000)])

        is_ground = classify_ground_array(np.vstack([ground, canopy]))

        assert is_ground[: len(ground)].all()
        assert not is_ground[len(ground) :].any()

    def test_a_hollow_with_enough_returns_is_ground(self) -> None:
        ground = _flat_plot(30.0, n=6_000)
        rng = np.random.default_rng(4)
        hollow = np.column_stack([rng.uniform(10.0, 13.0, (60, 2)), np.full(60, -4.0)])

        is_ground = classify_ground_array(np.vstack([ground, hollow]))

        assert is_ground[len(ground) :].all()

    def test_ground_steeper_than_the_limit_is_lost_and_the_limit_is_known(self) -> None:
        """45 degrees and the step: what docs/ml/TREE_DETECTION.md promises."""
        for slope, kept in ((1.0, True), (1.6, False)):
            ground = _flat_plot(30.0, n=6_000)
            ground[:, 2] += slope * ground[:, 0]
            cells = np.floor(ground[:, 0] - ground[:, 0].min()).astype(int)
            uphill = classify_ground_array(ground)[cells >= 20]
            assert uphill.any() == kept
