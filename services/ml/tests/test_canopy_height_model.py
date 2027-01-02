"""CHM allocation guards and a small, hand-checked raster."""

from unittest.mock import Mock

import numpy as np
import pytest

from pipeline import canopy_height_model
from pipeline.canopy_height_model import compute_chm_array


@pytest.mark.parametrize(
    "points",
    [
        [[0.0, 0.0, 5.0], [100000.0, 100000.0, 10.0]],
        [[-1e308, 0.0, 5.0], [1e308, 0.0, 10.0]],
    ],
)
def test_excessive_extent_is_refused_before_raster_allocation(monkeypatch, points):
    cloud = np.array(points)
    allocation = Mock(side_effect=AssertionError("Raster allocation reached"))
    monkeypatch.setattr(canopy_height_model.np, "full", allocation)

    with pytest.raises(ValueError, match=r"extent|budget"):
        compute_chm_array(cloud)

    allocation.assert_not_called()


@pytest.mark.parametrize("resolution", [0.0, -0.5, np.nan, np.inf, 1e-308, True, None])
def test_invalid_resolution_is_refused_before_raster_allocation(monkeypatch, resolution):
    cloud = np.array([[0.0, 0.0, 5.0], [1.0, 1.0, 10.0]])
    allocation = Mock(side_effect=AssertionError("Raster allocation reached"))
    monkeypatch.setattr(canopy_height_model.np, "full", allocation)

    with pytest.raises(ValueError, match=r"resolution|extent|budget"):
        compute_chm_array(cloud, resolution=resolution)

    allocation.assert_not_called()


@pytest.mark.parametrize(
    "points",
    [
        [[np.nan, 0.0, 5.0]],
        [[0.0, np.inf, 5.0]],
        [[0.0, 0.0, -np.inf]],
        [[0.0, 0.0, np.nan]],
        [[0.0, 0.0, 1e100]],
        [[1.0, 2.0]],
        [1.0, 2.0, 3.0],
        [["a", "b", "c"]],
    ],
)
def test_invalid_points_are_refused_before_raster_allocation(monkeypatch, points):
    cloud = np.array(points)
    allocation = Mock(side_effect=AssertionError("Raster allocation reached"))
    monkeypatch.setattr(canopy_height_model.np, "full", allocation)

    with pytest.raises(ValueError):
        compute_chm_array(cloud)

    allocation.assert_not_called()


@pytest.mark.parametrize(
    "options",
    [
        {"min_height": np.nan},
        {"min_height": np.inf},
        {"closing_size": -1},
        {"closing_size": 1.5},
        {"closing_size": np.inf},
        {"closing_size": 10**12},
    ],
)
def test_invalid_filter_options_are_refused_before_allocation(monkeypatch, options):
    cloud = np.array([[0.0, 0.0, 5.0]])
    allocation = Mock(side_effect=AssertionError("Raster allocation reached"))
    monkeypatch.setattr(canopy_height_model.np, "full", allocation)

    with pytest.raises(ValueError, match=r"min_height|closing_size"):
        compute_chm_array(cloud, **options)

    allocation.assert_not_called()


def test_grid_budget_uses_both_dimensions_including_the_extra_edge_cell(monkeypatch):
    cloud = np.array([[0.0, 0.0, 5.0], [1.0, 0.5, 10.0]])
    monkeypatch.setattr(canopy_height_model, "MAX_CHM_GRID_CELLS", 5, raising=False)
    allocation = Mock(side_effect=AssertionError("Raster allocation reached"))
    monkeypatch.setattr(canopy_height_model.np, "full", allocation)

    with pytest.raises(ValueError, match="budget"):
        compute_chm_array(cloud)

    allocation.assert_not_called()


def test_small_raster_at_the_budget_preserves_heights_and_transform(monkeypatch):
    monkeypatch.setattr(canopy_height_model, "MAX_CHM_GRID_CELLS", 6, raising=False)
    cloud = np.array(
        [[10.0, 20.0, 2.0], [10.1, 20.1, 4.0], [11.0, 20.0, 3.0],
         [11.0, 20.5, 5.0], [10.5, 20.0, -1.0]]
    )

    raster, transform = compute_chm_array(cloud, resolution=0.5, closing_size=0)

    np.testing.assert_equal(raster, [[4.0, np.nan, 3.0], [np.nan, np.nan, 5.0]])
    assert raster.dtype == np.float32
    assert (transform.x_min, transform.y_min, transform.resolution) == (10.0, 20.0, 0.5)
    assert (transform.n_rows, transform.n_cols) == (2, 3)


def test_small_canopy_hole_still_closes():
    cloud = np.array([[x, y, 5.0] for y in range(3) for x in range(3) if (x, y) != (1, 1)])

    raster, _ = compute_chm_array(cloud, resolution=1.0, closing_size=2)

    np.testing.assert_equal(raster, np.ones((3, 3)) * 5.0)
