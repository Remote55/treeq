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
    python -m tests.test_dbh_support arcs    # stems seen in part, and thin ones
    python -m tests.test_dbh_support shapes  # stems that are oval, or lean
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

    def test_an_ordinary_slice_is_fitted_on_the_points_around_its_median(self):
        rng = np.random.default_rng(3)
        slice_xy = np.vstack([_arc(0.17, 90, degrees=200, seed=4), _scatter(1.6, 20, rng)])
        median = np.median(slice_xy, axis=0)
        near = slice_xy[np.hypot(*(slice_xy - median).T) < 1.0]
        assert 2 * len(near) >= len(slice_xy), "the premise: an ordinary slice"
        circle, _ = qsm._fit_stem_circle(near, seed=0)

        assert qsm.measure_dbh(_at_breast_height(slice_xy))[0] == circle.radius * 200.0

    def test_a_trunk_wider_than_the_window_is_not_mistaken_for_two(self):
        """Its middle is empty too, so the median has few points near it.

        Cameroon trees 12 and 100 are like this, 180 and 153 cm across. They are
        past what the fit can report, so they are refused, and the reading kept
        beside the refusal is the one at the median.
        """
        rng = np.random.default_rng(9)
        trunk = np.vstack([_arc(1.1, 150, seed=10), _scatter(0.8, 9, rng)])
        near = trunk[np.hypot(*(trunk - np.median(trunk, axis=0)).T) < 1.0]
        assert 2 * len(near) < len(trunk), "the premise: the median looks like a gap"
        circle, _ = qsm._fit_stem_circle(near, seed=0)
        kept = min(circle.radius * 200.0, 120.0)

        assert qsm.measure_dbh(_at_breast_height(trunk)) == (kept, 0.0)

    def test_the_reading_kept_from_the_gap_is_refused_however_good_it_looks(self):
        """A ring of strays in the middle of a wide trunk fits a circle perfectly."""
        trunk = np.vstack([_arc(1.1, 200, seed=10), _arc(0.3, 40, seed=11)])
        assert qsm.measure_dbh(_at_breast_height(trunk[200:]))[1] >= GATE, "the premise"

        dbh, quality = qsm.measure_dbh(_at_breast_height(trunk))

        assert dbh == pytest.approx(60.0, abs=1.0) and quality == 0.0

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
        [(0.06, 60, 360), (0.10, 20, 180), (0.15, 15, 180), (0.30, 12, 180), (0.15, 80, 135)],
    )
    def test_a_real_stem_seen_from_one_side_is_kept(self, radius, n, degrees):
        dbh, quality = qsm.measure_dbh(_at_breast_height(_arc(radius, n, degrees=degrees)))
        assert quality >= GATE
        assert dbh == pytest.approx(200 * radius, rel=0.10)

    @pytest.mark.parametrize("noise", [0.005, 0.010])
    @pytest.mark.parametrize("dbh", [30, 60, 100])
    def test_an_arc_too_short_to_size_the_stem_is_refused(self, dbh, noise):
        """80 degrees of a 60 cm stem used to pass every time, up to 14 cm out."""
        for seed in range(10):
            rng = np.random.default_rng([dbh, seed])
            arc = _arc(dbh / 200, 150, degrees=80, seed=seed) + rng.normal(0, noise, (150, 2))
            assert qsm.measure_dbh(_at_breast_height(arc), seed=seed)[1] == 0.0

    def test_a_handful_of_points_that_fit_circles_of_every_size(self):
        """A real slice from a forest plot, in mm. It was reported as 118.3 cm;
        the labelled wood around it is about 36 cm across, and circles from 36 to
        118 cm all hold at least eight of the nine points."""
        points = [
            (-20, 0), (-40, 0), (0, 0), (-150, -110), (-410, -120),
            (30, 10), (130, -10), (70, 20), (10, 20),
        ]  # fmt: skip
        for seed in range(5):
            assert qsm.measure_dbh(_at_breast_height(np.array(points) / 1000), seed=seed)[1] == 0.0

    def test_points_that_leave_the_size_open_are_refused_for_that_alone(self, monkeypatch):
        """15 rough points over 130 degrees of an 80 cm stem: give or take 5.2 cm."""
        monkeypatch.setattr(qsm, "ASSUMED_OUT_OF_ROUND", 0.0)
        rough = np.random.default_rng([1, 1]).normal(0, 0.015, (15, 2))
        arc = _at_breast_height(_arc(0.40, 15, degrees=130, seed=1) + rough)
        assert qsm.measure_dbh(arc)[1] == 0.0

        monkeypatch.setattr(qsm, "MAX_DBH_MARGIN_CM", 6.0)
        assert qsm.measure_dbh(arc)[1] >= GATE, "the premise: nothing else refuses it"

    @pytest.mark.parametrize("degrees", [360, 180, 130])
    def test_a_stem_past_the_limit_is_refused_and_not_reported_at_the_limit(self, degrees):
        """130 cm seen from one side used to come back as a good 119."""
        for seed in range(5):
            stem = _arc(0.65, 400, degrees=degrees, seed=seed)
            assert qsm.measure_dbh(_at_breast_height(stem), seed=seed)[1] == 0.0

    def test_twigs_inside_the_tolerance_do_not_pull_the_circle(self):
        """Half a stem with a branch against it. Counting points, the circle
        leaned out to catch the branch as well."""
        errors = []
        for seed in range(20):
            rng = np.random.default_rng(seed)
            stem = _arc(0.15, 200, degrees=170, seed=seed)
            twig = _strip(0.25, 0.02, 25, rng) + np.array([0.0, -0.165])
            dbh, quality = qsm.measure_dbh(
                _at_breast_height(np.vstack([stem, twig])), seed=seed
            )
            assert quality >= GATE
            errors.append(abs(dbh - 30.0))
        assert max(errors) < 1.0

    def test_a_shoot_against_the_bark_does_not_pull_the_circle(self):
        """Inside the 2 cm tolerance, so only its distance from the rest tells."""
        errors = []
        for seed in range(20):
            shoot = _scatter(0.012, 20, np.random.default_rng(seed)) + np.array([0.175, 0.0])
            slice_ = np.vstack([_arc(0.15, 100, seed=seed), shoot])
            errors.append(abs(qsm.measure_dbh(_at_breast_height(slice_), seed=seed)[0] - 30.0))
        assert np.median(errors) < 0.2

    def test_the_search_starts_from_the_closest_circle_not_the_fullest(self):
        """Half a stem and a twig. The fullest circle is 1.4 cm out at the median."""
        errors = []
        for seed in range(30):
            twig = _strip(0.25, 0.02, 30, np.random.default_rng(seed)) - [0.0, 0.165]
            circle = qsm._closest_circle(
                np.vstack([_arc(0.15, 150, degrees=180, seed=seed), twig]),
                n_iterations=500, inlier_tolerance=0.02, max_radius_m=0.6,
                rng=np.random.default_rng(seed),
            )  # fmt: skip
            errors.append(200 * abs(circle[2] - 0.15))
        assert np.median(errors) < 1.0

    def test_two_planks_facing_each_other_are_not_a_stem(self):
        for seed in range(10):
            rng = np.random.default_rng(seed)
            planks = [_strip(0.15, 0.02, 60, rng) + np.array([-0.075, y]) for y in (-0.16, 0.14)]
            assert qsm.measure_dbh(_at_breast_height(np.vstack(planks)), seed=seed)[1] == 0.0

    @pytest.mark.parametrize(("dbh", "degrees"), [(50, 60), (30, 80)])
    def test_loose_points_do_not_lengthen_a_short_arc(self, dbh, degrees):
        """30 returns from undergrowth, each within reach of the next, used to
        turn 60 degrees of bark into 120: up to 19 cm out at full confidence."""
        for seed in range(20):
            rng = np.random.default_rng(seed)
            angle = rng.uniform(0, 2 * math.pi, 30)
            reach = dbh / 200 + rng.uniform(0, 0.3, 30)
            loose = np.column_stack([reach * np.cos(angle), reach * np.sin(angle)])
            arc = _arc(dbh / 200, 150, degrees=degrees, seed=seed)
            slice_ = _at_breast_height(np.vstack([arc, loose]))
            assert qsm.measure_dbh(slice_, seed=seed)[1] == 0.0

    @pytest.mark.parametrize("dbh", [20, 40, 60])
    def test_the_margin_covers_a_stem_that_is_not_round(self, dbh):
        """10% wider one way than the other, from any side. Half of it fits a
        circle perfectly, 4 cm out at 40 cm, and the margin said 0.5."""
        angle = np.linspace(0, 2 * math.pi, 3600, endpoint=False)
        outline = np.column_stack([1.05 * np.cos(angle), 0.95 * np.sin(angle)]) * dbh / 200
        for seed in range(24):
            rng = np.random.default_rng(seed)
            facing = outline @ [math.cos(seed * math.pi / 12), math.sin(seed * math.pi / 12)]
            half = outline[facing > 0][rng.integers(0, int((facing > 0).sum()), 200)]
            circle, _ = qsm._fit_stem_circle(half + rng.normal(0, 0.003, (200, 2)), seed=seed)
            # The margin is first order, and short by up to 15% for that.
            assert abs(200 * circle.radius - dbh) <= 1.15 * 200 * circle.margin

    @pytest.mark.parametrize(
        ("dbh", "degrees", "kept"), [(45, 180, True), (90, 180, False), (90, 360, True)]
    )
    def test_a_wide_stem_has_to_be_seen_from_more_than_one_side(self, dbh, degrees, kept):
        """9% of 90 cm is more than the 5 cm a reported diameter may be out."""
        stem = _at_breast_height(_arc(dbh / 200, 400, degrees=degrees))
        assert (qsm.measure_dbh(stem)[1] >= GATE) == kept

    def test_map_coordinates_do_not_change_the_diameter(self):
        stem = _arc(0.17, 60, degrees=200, seed=4)
        here = qsm.measure_dbh(_at_breast_height(stem))
        there = qsm.measure_dbh(_at_breast_height(stem + np.array([512_345.67, 1_678_901.23])))
        assert there == pytest.approx(here, abs=1e-4)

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
    with ProcessPoolExecutor(2) as pool:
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


def _partial_stem(rng: np.random.Generator, degrees: float) -> tuple[float, np.ndarray]:
    """A stem of any size seen over part of its girth, with bark noise and twigs."""
    dbh, n = rng.uniform(10, 110), int(rng.choice([20, 50, 150, 400]))
    arc = _arc(dbh / 200, n, degrees=degrees, seed=int(rng.integers(2**31)))
    arc += rng.normal(0, rng.choice([0.0, 0.01]), (n, 2))
    twigs = rng.uniform(-0.5, 0.5, (int(n * rng.choice([0.0, 0.05, 0.12])), 2))
    return dbh, np.vstack([arc, twigs])


def _arc_row(degrees: float, trials: int) -> str:
    """Reported, and reported more than 5 cm wrong: the fit before this one, and now."""
    rng = np.random.default_rng(int(degrees))
    before, now = [], []
    for seed in range(trials):
        dbh, xy = _partial_stem(rng, degrees)
        *centre, radius, ratio = qsm._ransac_circle_fit(xy, rng=np.random.default_rng(seed))
        with pytest.MonkeyPatch.context() as as_it_was:
            as_it_was.setattr(qsm, "MIN_SEEN_ARC_DEG", 0.0)
            if ratio >= GATE and qsm._circle_is_supported(xy, (*centre, radius)):
                before.append(abs(200 * radius - dbh))
        reading, quality = qsm.measure_dbh(_at_breast_height(xy), seed=seed)
        if quality >= GATE:
            now.append(abs(reading - dbh))
    cells = [
        f"{100 * len(off) / trials:10.0f}{100 * sum(o > 5 for o in off) / trials:10.1f}"
        f"{np.median(off) if off else float('nan'):10.2f}"
        for off in (before, now)
    ]
    return f"{degrees:7.0f}" + " |".join(cells)


def _print_arcs(trials: int = 1000) -> None:
    print("degrees   before: reported %, >5 cm off %, median error cm | now: the same")
    arcs = (40, 60, 80, 100, 120, 150, 180, 360)
    with ProcessPoolExecutor(2) as pool:
        print(*pool.map(_arc_row, arcs, [trials] * len(arcs)), sep="\n")

    print("\nPercent of 100 whole thin stems reported, by points in the slice and share of twigs")
    print(f"{'DBH cm':>7s}" + "".join(f"{f'{n} / {t}%':>12s}" for n in (40, 100, 400) for t in (0, 5, 12)))
    for dbh in (5, 6, 8, 10, 12, 15, 20):
        row = ""
        for n in (40, 100, 400):
            for twigs in (0, 5, 12):
                rng = np.random.default_rng([dbh, n, twigs])
                kept = 0
                for seed in range(100):
                    ring = _arc(dbh / 200, n - n * twigs // 100, seed=int(rng.integers(2**31)))
                    xy = np.vstack([ring, rng.uniform(-0.3, 0.3, (n * twigs // 100, 2))])
                    kept += qsm.measure_dbh(_at_breast_height(xy), seed=seed)[1] >= GATE
                row += f"{kept:12d}"
        print(f"{dbh:7d}{row}")


def _scan(
    dbh: float, ratio: float, lean_deg: float, sides: tuple[float, ...], rng: np.random.Generator
) -> np.ndarray:
    """200 returns from a stem `ratio` times as wide one way as the other, leaning
    along x, from scanners far off in the directions `sides`."""
    angle = np.linspace(0, 2 * math.pi, 3600, endpoint=False)
    outline = np.column_stack([ratio * np.cos(angle), np.sin(angle)])
    edge = np.roll(outline, -1, axis=0) - outline
    outline *= math.pi * dbh / 100 / np.hypot(*edge.T).sum()  # the same tape reading
    facing = np.column_stack([edge[:, 1], -edge[:, 0]])
    points = []
    for side in sides:
        ray = np.array([math.cos(side), math.sin(side)])
        # Even across the view, so thin where the bark turns away; none past 80 degrees.
        seen = facing @ ray
        seen[seen < math.cos(math.radians(80)) * np.hypot(*facing.T)] = 0.0
        hits = outline[rng.choice(len(outline), 200 // len(sides), p=seen / seen.sum())]
        points.append(hits + rng.normal(0, 0.005, (len(hits), 1)) * ray)
    xy = np.vstack(points)
    z = rng.uniform(1.15, 1.45, len(xy))
    xy[:, 0] += (z - 1.3) * math.tan(math.radians(lean_deg))
    return np.column_stack([xy, z])


def _shape_row(dbh: float, ratio: float, lean_deg: float, views: int, trials: int) -> str:
    off = []
    for seed in range(trials):
        rng = np.random.default_rng([seed, 31])
        first = rng.uniform(0, 2 * math.pi)
        sides = tuple(first + 2 * math.pi * k / 3 for k in range(views))
        reading, quality = qsm.measure_dbh(_scan(dbh, ratio, lean_deg, sides, rng), seed=seed)
        if quality >= GATE:
            off.append(abs(reading - dbh))
    wrong = 100 * sum(o > 5 for o in off) / trials
    return (
        f"{dbh:6.0f}{ratio:8.2f}{lean_deg:8.0f}{views:8d}{100 * len(off) / trials:12.1f}"
        f"{wrong:12.1f}{max(off, default=float('nan')):10.1f}"
    )


def _print_shapes(trials: int = 200) -> None:
    oval = [
        (dbh, ratio, 0, views)
        for dbh in (20, 30, 45, 60, 80)
        for ratio in (1.0, 1.1, 1.2)
        for views in (1, 2)
    ]
    leaning = [(30, 1.0, lean, views) for lean in (5, 10, 15, 20) for views in (1, 3)]
    print("DBH cm  ratio  lean deg  scans  reported %  >5 cm off %  worst cm")
    jobs = [(*job, trials) for job in oval + leaning]
    with ProcessPoolExecutor(2) as pool:
        print(*pool.map(_shape_row, *zip(*jobs, strict=True)), sep="\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["arcs"]:
        _print_arcs()
    elif sys.argv[1:] == ["shapes"]:
        _print_shapes()
    elif sys.argv[1:] == ["cost"]:
        _print_cost(pytest.MonkeyPatch())
    else:
        _print_null_model()
