"""When a circle at breast height is evidence of a stem, and when it is not.

On the labelled rubber plot a segment holding two real trees was reported as one
76.0 cm stem at fit quality 0.88. The slice held 241 points, but its median fell
between the trunks, so the circle was fitted to the 8 points that happened to be
near there; the 7 it explained cover 29 degrees of it. Another segment scored 1.0
on five points. The inlier ratio cannot object, because a few points are easy to
fit and the ratio never says how many there were, or how far round they go.

The support rule comes from what this RANSAC does to points holding no circle,
not from any cohort this project reports accuracy on. The derivation is in
docs/ml/DBH_SUPPORT.md. Its tables are printed, from services/ml, by

    python -m tests.test_dbh_support         # the null model; no data needed
    python -m tests.test_dbh_support cost    # what it does to both cohorts
"""

from __future__ import annotations

import math
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial

import numpy as np
import pytest

from pipeline import qsm

GATE = qsm.MIN_DBH_FIT_QUALITY


def _at_breast_height(xy: np.ndarray) -> np.ndarray:
    return np.column_stack([xy, np.full(len(xy), 1.3)])


def _arc(radius: float, n: int, *, degrees: float = 360.0, at=(0.0, 0.0), seed: int = 0):
    """A stem surface as a scanner sees it: part of a ring, 5 mm of noise."""
    rng = np.random.default_rng(seed)
    angle = rng.uniform(0, math.radians(degrees), n)
    ring = radius * np.column_stack([np.cos(angle), np.sin(angle)])
    return ring + rng.normal(0, 0.005, (n, 2)) + np.asarray(at)


def _scatter(radius: float, n: int, rng: np.random.Generator) -> np.ndarray:
    """Points spread evenly over a disc. There is no circle to find."""
    r, angle = radius * np.sqrt(rng.random(n)), rng.uniform(0, 2 * math.pi, n)
    return np.column_stack([r * np.cos(angle), r * np.sin(angle)])


def _strip(length: float, width: float, n: int, rng: np.random.Generator) -> np.ndarray:
    """A straight piece of wood crossing the slice: a branch, a plank, a log."""
    return np.column_stack([rng.uniform(0, length, n), rng.uniform(0, width, n)])


def _two_stems_and_strays() -> np.ndarray:
    """The median of this slice lands on the strays, as it did on the rubber plot.

    These strays go all the way round, so the circle through them is one the
    support rule lets by. Only looking in the right place avoids it.
    """
    angle = np.array([0.1, 0.9, 1.9, 2.8, 3.9, 4.6, 5.5])
    strays = 0.38 * np.column_stack([np.cos(angle), np.sin(angle)]) + [1.5, 0.0]
    return np.vstack(
        [
            _arc(0.15, 116, seed=1),
            strays,
            [[1.5, 0.1]],
            _arc(0.11, 117, at=(3.0, 0.0), seed=2),
        ]
    )


class TestTheStemIsChosenNotTheGap:
    def test_two_stems_report_a_stem_and_not_the_circle_between_them(self):
        dbh, quality = qsm.measure_dbh(_at_breast_height(_two_stems_and_strays()))
        assert min(abs(dbh - 30.0), abs(dbh - 22.0)) < 1.0, f"{dbh:.1f} cm is neither stem"
        assert quality >= GATE

    def test_an_ordinary_slice_is_fitted_on_exactly_the_points_it_always_was(self):
        """Two published evidence files are derived from this function."""
        rng = np.random.default_rng(3)
        slice_xy = np.vstack([_arc(0.17, 90, degrees=200, seed=4), _scatter(1.6, 20, rng)])
        median = np.median(slice_xy, axis=0)
        near = slice_xy[np.hypot(*(slice_xy - median).T) < 1.0]
        *_, radius, ratio = qsm._ransac_circle_fit(near, rng=np.random.default_rng(0))

        assert qsm.measure_dbh(_at_breast_height(slice_xy)) == (radius * 200.0, ratio)

    def test_a_trunk_wider_than_the_window_is_not_mistaken_for_two(self):
        """Its middle is empty too, so the median has few points near it.

        Cameroon trees 12 and 100 are like this, 180 and 153 cm across. They are
        past what the fit can report and stay refused, with the reading they
        always had, not a new one taken from one side of the trunk.
        """
        rng = np.random.default_rng(9)
        trunk = np.vstack([_arc(1.1, 150, seed=10), _scatter(0.8, 9, rng)])
        near = trunk[np.hypot(*(trunk - np.median(trunk, axis=0)).T) < 1.0]
        assert 2 * len(near) < len(trunk), "the premise: the median looks like a gap"
        *_, radius, _ = qsm._ransac_circle_fit(near, rng=np.random.default_rng(0))

        assert qsm.measure_dbh(_at_breast_height(trunk)) == (radius * 200.0, 0.0)

    def test_tracking_starts_on_a_stem_when_two_share_the_segment(self):
        """The first slice has the same median, so it had the same gap."""
        rng = np.random.default_rng(5)
        z = rng.uniform(0, 8, 6000)
        alone = np.column_stack([_arc(0.15, 6000, seed=6), z])
        other = np.column_stack([_arc(0.15, 6000, at=(3.0, 0.0), seed=7), z])

        expected = qsm.track_stem(alone).volume_m3
        assert qsm.track_stem(np.vstack([alone, other])).volume_m3 == pytest.approx(
            expected, rel=0.05
        )


class TestThinSupportIsNotAGoodFit:
    @pytest.mark.parametrize(
        ("radius", "n", "enough"),
        [(0.30, 5, False), (0.30, 6, False), (0.30, 8, True), (0.10, 9, False), (0.10, 13, True)],
    )
    def test_how_many_points_a_circle_needs_depends_on_its_size(self, radius, n, enough):
        """Even exactly on the circle. A 2 cm band is most of a thin stem."""
        angle = np.linspace(0, 2 * math.pi, n, endpoint=False)
        ring = radius * np.column_stack([np.cos(angle), np.sin(angle)])
        dbh, quality = qsm.measure_dbh(_at_breast_height(ring))
        # The diameter still comes back: QSM_LOW_FIT_QUALITY refuses a reading,
        # QSM_INVALID says there was none.
        assert dbh == pytest.approx(200 * radius, abs=0.1)
        assert quality == (1.0 if enough else 0.0)

    def test_the_rubber_plot_circle_itself(self):
        """Seven points over 29 degrees. A straight piece could cover 52."""
        angle = np.radians([141, 152, 155, 156, 156, 166, 170])
        arc = 0.38 * np.column_stack([np.cos(angle), np.sin(angle)])
        assert not qsm._circle_is_supported(np.vstack([arc, [[0.0, 0.0]]]), (0.0, 0.0, 0.38))

    def test_a_straight_piece_of_wood_however_densely_scanned(self):
        """A +/-2 cm band is wide enough for a straight branch to sit in."""
        branch = _strip(0.30, 0.03, 500, np.random.default_rng(8))
        _, _, _, ratio = qsm._ransac_circle_fit(branch, rng=np.random.default_rng(0))
        assert ratio >= GATE, "the premise: the ratio alone accepts it"
        assert qsm.measure_dbh(_at_breast_height(branch))[1] < GATE

    @pytest.mark.parametrize(
        ("radius", "n", "degrees"),
        [(0.06, 60, 360), (0.10, 20, 180), (0.15, 15, 180), (0.30, 12, 180), (0.15, 80, 120)],
    )
    def test_a_real_stem_seen_from_one_side_is_kept(self, radius, n, degrees):
        dbh, quality = qsm.measure_dbh(_at_breast_height(_arc(radius, n, degrees=degrees)))
        assert quality >= GATE
        assert dbh == pytest.approx(200 * radius, rel=0.10)

    def test_the_run_v2_candidate_refuses_on_the_same_evidence(self):
        angle = np.linspace(0, 2 * math.pi, 6, endpoint=False)
        ring = 0.3 * np.column_stack([np.cos(angle), np.sin(angle)])
        thin = qsm.measure_dbh_candidate(_at_breast_height(ring), datum_m=0.0)
        assert thin.fit_quality == 0.0 and thin.dbh_cm == pytest.approx(60.0, abs=0.1)

        stem = qsm.measure_dbh_candidate(_at_breast_height(_arc(0.15, 60)), datum_m=0.0)
        assert stem.fit_quality is not None and stem.fit_quality >= GATE


def _three_clumps(n: int, rng: np.random.Generator) -> np.ndarray:
    """Three small branches. A circle through three things always exists."""
    return _scatter(0.30, 3, rng)[rng.integers(0, 3, n)] + _scatter(0.01, n, rng)


#: Slices with no stem in them, by name so a worker process can be told which.
NULLS = {
    f"scatter over {2 * size:.2f} m": partial(_scatter, size)
    for size in (3.0, 1.0, 0.62, 0.32, 0.17, 0.12, 0.08, 0.07)
} | {
    f"straight piece {100 * length:.0f} x {100 * width:.0f} cm": partial(_strip, length, width)
    for length, width in ((0.2, 0.03), (0.4, 0.03), (0.4, 0.06), (0.6, 0.06))
} | {"three 2 cm clumps within 60 cm": _three_clumps}


def _null_slices(name: str, n: int, trials: int) -> np.ndarray:
    """Per slice: inliers of the best circle, and whether measure_dbh accepts it."""
    rng = np.random.default_rng([n, trials, *name.encode("ascii")])
    rows = []
    for trial in range(trials):
        xy = NULLS[name](n, rng)
        ratio = qsm._ransac_circle_fit(xy, rng=np.random.default_rng(trial))[3]
        accepted = qsm.measure_dbh(_at_breast_height(xy), seed=trial)[1] >= GATE
        rows.append((round(ratio * n), accepted))
    return np.array(rows)


def test_points_holding_no_circle_are_rarely_reported_as_one():
    """The constant's own derivation, in miniature, so the two cannot drift."""
    runs = [
        (n, _null_slices(f"scatter over {size} m", n, 60))
        for size in ("2.00", "0.64", "0.24")
        for n in (5, 10, 20, 50)
    ]
    ratio_only = np.mean([rows[:, 0] >= GATE * n for n, rows in runs])
    assert ratio_only > 0.10, "the premise: the ratio alone is easy to pass"
    assert np.mean([rows[:, 1] for _, rows in runs]) <= qsm.MAX_FALSE_CIRCLE_RATE


def _print_null_model(trials: int = 1000) -> None:
    counts = (5, 6, 8, 10, 15, 20, 30, 50, 200)
    jobs = [(name, n, trials) for name in NULLS for n in counts]
    with ProcessPoolExecutor(8) as pool:
        runs = dict(zip(jobs, pool.map(_null_slices, *zip(*jobs, strict=True)), strict=True))

    header = "".join(f"{n:>13d}" for n in counts)
    print(f"Percent of {trials} slices accepted: ratio >= {GATE} alone -> measure_dbh now")
    print(f"{'points in the slice':32s}{header}")
    for name in NULLS:
        cells = [
            (100 * np.mean(rows[:, 0] >= GATE * n), 100 * np.mean(rows[:, 1]))
            for n in counts
            for rows in [runs[name, n, trials]]
        ]
        print(f"{name:32s}" + "".join(f"{old:6.1f} ->{new:4.1f}" for old, new in cells))

    limit = qsm.MAX_FALSE_CIRCLE_RATE
    print(f"\nFewest points on the circle that are rarer than {limit:.0%}: simulated / rule")
    print(f"{'points in the slice':32s}{header}")
    for size in (0.62, 0.32, 0.17, 0.12, 0.08):
        row = ""
        for n in counts:
            best = runs[f"scatter over {2 * size:.2f} m", n, trials][:, 0]
            simulated = next((k for k in range(4, n + 1) if np.mean(best >= k) <= limit), "-")
            rule = next(
                (
                    k
                    for k in range(4, n + 1)
                    if qsm._circles_by_chance(n, k, size - 0.02, 0.02) <= limit
                ),
                "-",
            )
            row += f"{f'{simulated} / {rule}':>13s}"
        print(f"{f'DBH {200 * (size - 0.02):.0f} cm':32s}{row}")


def _print_cost(monkeypatch: pytest.MonkeyPatch) -> None:
    """Accurate trees the support rule refuses as clouds thin. Nothing is fitted here."""
    from pipeline.cameroon_eval import load_cameroon_cohort
    from pipeline.demol_eval import load_demol_cohort
    from pipeline.wood_leaf_separation import segment_wood_leaf
    from scripts import derive_cameroon_evidence as cameroon
    from scripts import derive_demol_evidence as demol

    cohorts = {
        "Demol": lambda cap: load_demol_cohort(
            demol.COHORT, max_points=cap, sample_seed=0, formal=False
        ),
        "Cameroon": lambda cap: load_cameroon_cohort(
            cameroon.ARCHIVE, cameroon.GROUND_TRUTH_CSV, max_points=cap, sample_seed=0
        ),
    }
    print("cohort     trees  points/tree  median slice  passed ratio  refused: <=5 cm off  >5 cm off")
    for name, load in cohorts.items():
        for cap in (20_000, 4_000, 2_000, 1_000):
            slices, passed, lost, caught = [], 0, 0, 0
            for tree in load(cap):
                points = np.asarray(tree.points, dtype=float)
                wood = points[np.asarray(segment_wood_leaf(points)) == 0]
                slices.append(int((np.abs(wood[:, 2] - 1.3) <= 0.15).sum()))
                _, quality = qsm.measure_dbh(wood)
                with monkeypatch.context() as without_the_rule:
                    without_the_rule.setattr(qsm, "_circle_is_supported", lambda *_, **__: True)
                    dbh, ratio = qsm.measure_dbh(wood)
                if ratio >= GATE:
                    passed += 1
                    accurate = abs(dbh - tree.gt_dbh_cm) <= 5
                    lost += quality < GATE and accurate
                    caught += quality < GATE and not accurate
            print(
                f"{name:10s}{len(slices):6d}{cap:13d}{np.median(slices):14.0f}{passed:14d}"
                f"{lost:21d}{caught:12d}"
            )


if __name__ == "__main__":
    if sys.argv[1:] == ["cost"]:
        _print_cost(pytest.MonkeyPatch())
    else:
        _print_null_model()
