"""Step 6: Quantitative Structure Model — DBH + volume from wood points.

Implementation (this file):
- DBH from a circle fitted to a 1.3 m horizontal slice of wood points: the
  sampled circle that lies closest, then robust least squares from there
- Height from the highest point that is not a stray (`measure_height`)
- Stem volume by following the trunk upward disc by disc (`track_stem`) and
  integrating what is there. No constant fitted to any cohort.
- Whole-tree volume still via the taper equation V = (π/4) × DBH² × H ×
  form_factor, whose total factor was calibrated against harvested whole trees.
  Branch volume is the residual between the two.

So the stem is measured and the crown is estimated, because nothing here models
a branch. `estimate_volume_sectional` is the older per-slice integrator kept for
comparison; it fits every slice independently and overestimates real stems by
4.5x to 19x, which is what track_stem exists to fix.
Future work: full branch-level cylinder QSM with cover sets (Raumonen 2013).

References:
- Raumonen et al. 2013 — TreeQSM (Remote Sensing, 5(2), 491-520)
- Cao et al. 2019 — Wood volume from taper equations (review)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
from scipy.spatial import cKDTree
from scipy.special import bdtrc, stdtrit

# Form factors: V_actual / V_cylinder, where V_cylinder = (π/4)·DBH²·H.
#
# Both are measured from the 65 destructively harvested trees in
# data/raw/zenodo_belgium (Demol et al.) — cylinder computed from the felled
# tree's own tape-measured DBH and height, so neither constant absorbs any
# error this pipeline makes. Leave-one-site-out, refitting on four sites and
# scoring the fifth, gives 12.8% MAPE for the stem factor and 10.6% for the
# total: the value is stable across sites (0.393-0.412 and 0.573-0.601), so it
# transfers rather than memorising a site.
#
# The previous single constant 0.50 was cited to an FAO range and matched
# neither quantity. It sat above 63 of 65 measured stem factors while the
# evaluation scored it against whole-tree volume, where it ran 13.4% low. Two
# errors in opposite directions, partially cancelling, reported as one number.
#
# ⚠️ Belgium: ash, beech, larch, Scots pine. No tropical hardwood has been
#    measured this way here. These are the best numbers we have, not universal
#    ones, and a Thai validation cohort should re-derive them.
STEM_FORM_FACTOR = 0.403
TOTAL_TREE_FORM_FACTOR = 0.587

# The RANSAC inlier ratio a breast-height circle must reach to be reported.
#
# This was 0.20, argued as the floor below which a circle describes nothing: at
# 0.20 four out of five points sit off it, so the radius is not a measurement of
# anything. That argument is still correct, and it is still the wrong threshold,
# because a floor is not a detector. "Is this a circle at all" and "is this
# circle good enough to trust" are different questions, and the product needs
# the second one answered.
#
# Measured on the single-tree path (compute_qsm calls measure_dbh with the same
# arguments, so this is that path's own distribution) - 65 Demol trees x 3 seeds
# x 3 point densities of 200k, 12k and 4k per tree, spanning a single-tree upload
# down to one tree's share of a 50-tree plot. 585 fits against taped DBH:
#
#     gate    kept   good lost   bad kept    MAE cm   worst cm
#     0.20     584           0         13      1.56      64.67
#     0.70     564          11          4      1.14      59.74
#     0.78     557          14          0      0.98       3.41
#     0.80     552          19          0      0.97       3.41
#     0.90     510          61          0      0.95       3.41
#
# "bad" is an error over 5 cm. At 0.20 thirteen of them are reported as results,
# the worst reading 64.67 cm out on a taped stem - because a slice holding few
# points is EASY to fit: with fifteen points a circle can pass near all of them
# and still be the wrong circle. The ratio RISES as the measurement becomes
# meaningless, which is why the old gate went quiet exactly where it was needed.
#
# 0.78 is where the last bad fit is caught, and that is precisely why it is not
# the value used. It sits on the boundary of the worst case these 65 trees happen
# to contain (LXDC5 at 0.750, FEXC14 at 0.778); a 66th tree would move it. 0.80
# clears that boundary with a margin for 5 further fits out of 571 - 0.9%.
#
# The plot path is a different computation - a grid ground classifier, KNN-IDW
# normalisation and, at the time, a watershed ran first - so it was measured
# separately, on a plot built the way tests/test_plot_pipeline_real_trees.py
# builds one: 16 real Demol scans stood at 14 m spacing on a sloped ground plane,
# 447,089 points, every stage running for real. All 16 detected and measured, and fit quality is
# bimodal: fifteen fits between 0.913 and 1.000, and FEXC14 at 0.537 reading
# 25.6 cm against a taped 39.8. Any gate from 0.60 to 0.90 drops that one and
# nothing else, moving plot MAE from 1.61 cm to 0.77 cm and worst-case error from
# 14.18 cm to 1.60 cm. On a real plot this threshold costs nothing at all.
#
# Feeding ONE tree to the plot path looks far worse - good and bad fits overlap
# between 0.10 and 0.69 there - but that is the misuse single_tree.py exists to
# replace, not evidence about this constant.
#
# All of this was measured with the fit that kept the circle holding the most
# points. _fit_stem_circle replaced it and the threshold was not chosen again.
#
# The honest downgrade: 0.20 was a statement about arithmetic, true anywhere.
# 0.80 is fitted to 65 temperate trees and inherits every limit that cohort has
# - see allometric.CARBON_VALIDATION_NOTE.
#
# What it costs: two trees are now refused outright rather than measured. FEXC14
# is refused correctly - it reads 25-26 cm against a taped 39.8 on every seed,
# density and path, and was the single worst fit on the plot too. LXDC4 is the
# real loss: 22.6-23.6 cm against a taped 23.6, accurate, and gone, because its
# slice is messy enough that no fit explains much of it. An excluded tree is
# reported as excluded with its reason code in
# PipelineDiagnostics.excluded_segments. A tree that is 14 cm wrong is reported
# as a measurement.
MIN_DBH_FIT_QUALITY = 0.80

#: How often a slice holding no circle may still be accepted as one.
#:
#: The ratio above says what share of the points a circle explains, never how
#: many there were: 5 of 5 scores a perfect 1.0. On the labelled rubber plot that
#: reported a 76.0 cm stem from seven points covering 29 degrees of it. This is
#: the conventional 1%, applied to a null model rather than fitted to any cohort.
#: See _circle_is_supported and docs/ml/DBH_SUPPORT.md.
MAX_FALSE_CIRCLE_RATE = 0.01

#: How much of the stem has to be seen, in degrees round it. On a shorter arc the
#: radius hangs on a few millimetres of bulge, and a few points of bark or twig
#: move the diameter by tens of centimetres. One scanner position sees close to
#: half a stem. Chosen on synthetic stems: see docs/ml/DBH_SUPPORT.md.
MIN_SEEN_ARC_DEG = 100.0
#: Seen means by this share of the points: the shortest arc that holds them is
#: what counts. Measured end to end instead, a few loose returns from undergrowth
#: turned 60 degrees of bark into 120.
SEEN_SHARE = 0.9

#: How far from round a stem may be, as (widest - narrowest) / mean diameter.
#: The points cannot say: half an oval fits a circle of the wrong size to the
#: millimetre. An assumption, not a measurement. Butt ends of spruce logs average
#: 17% (doi:10.1007/s10342-020-01309-0) and breast height is rounder than the
#: butt (doi:10.17221/13/2012-JFS).
ASSUMED_OUT_OF_ROUND = 0.10

#: Widest 95% margin on a reported diameter, either way. More than 5 cm off is
#: what the table above already calls a bad fit.
MAX_DBH_MARGIN_CM = 5.0

#: Crown volume as a multiple of stem volume, used only when the taper equation
#: contradicts the measurement.
#:
#: In the Demol cohort a whole tree is 1.489x its harvested stem, so the crown is
#: 0.489 stems. Between sites that runs 1.351 to 1.638 and between individuals
#: the crown is 8% to 56% of the tree, so it is a cohort mean, not a property of
#: any one tree. It is the fallback rather than the main route because expanding
#: a measured stem this way scores 17.7% against harvested whole-tree volume
#: where the taper equation scores 10.0%.
CROWN_EXPANSION = 0.489

#: Fewer discs than this and the stem was not really followed — a sapling, or a
#: scan too occluded to track. The taper equation answers instead, from DBH and
#: height alone.
MIN_TRACKED_CYLINDERS = 5

# Kept so existing callers keep resolving; the stem factor is what it meant.
DEFAULT_FORM_FACTOR = STEM_FORM_FACTOR


@dataclass
class QsmResult:
    """QSM output for a single tree."""

    dbh_cm: float
    height_m: float
    stem_volume_m3: float
    branches_volume_m3: float
    total_volume_m3: float
    n_cylinders: int  # discs integrated up the stem; 1 means the taper fallback
    model_quality: float  # 0-1 fit quality (RANSAC inlier ratio for DBH)
    #: Share of crown points that can be traced back to the trunk as branches.
    #:
    #: Not used to compute anything. pipeline/skeleton.py measures crown volume
    #: correctly on synthetic cylinders and is 1490% out on real crowns, because
    #: branches in a real crown cannot be told apart at this point density —
    #: which is why the volume stays with the equation. What the trace does say
    #: is how much of a crown holds together as followable wood at all: 0% to
    #: 73% across the reference trees. A crown at the low end is one whose ~30%
    #: share of the tree rests on an equation and nothing else.
    crown_resolved_fraction: float | None = None


def _ransac_circle_fit(
    xy: np.ndarray,
    *,
    n_iterations: int = 200,
    inlier_tolerance: float = 0.02,
    max_radius_m: float = 0.6,
    rng: np.random.Generator | None = None,
) -> tuple[float, float, float, float]:
    """RANSAC circle fit on 2D points.

    Args:
        xy: (N, 2) 2D points
        n_iterations: Number of RANSAC iterations
        inlier_tolerance: Max residual (m) to count as inlier
        max_radius_m: Maximum plausible trunk radius (60 cm → DBH ≤ 120 cm)
        rng: RNG (seed reproducibility)

    Returns:
        (cx, cy, radius, inlier_ratio)
    """
    if rng is None:
        rng = np.random.default_rng(0)
    n = len(xy)
    if n < 3:
        return float(xy[:, 0].mean()), float(xy[:, 1].mean()), 0.0, 0.0

    best_inliers = 0
    best_residual = float("inf")
    best = (float(xy[:, 0].mean()), float(xy[:, 1].mean()), 0.0)
    for _ in range(n_iterations):
        idx = rng.choice(n, size=3, replace=False)
        p1, p2, p3 = xy[idx]
        # Circumcircle of 3 points
        a = p2 - p1
        b = p3 - p1
        d = 2 * (a[0] * b[1] - a[1] * b[0])
        if abs(d) < 1e-9:
            continue
        ux = (b[1] * (a[0] ** 2 + a[1] ** 2) - a[1] * (b[0] ** 2 + b[1] ** 2)) / d
        uy = (a[0] * (b[0] ** 2 + b[1] ** 2) - b[0] * (a[0] ** 2 + a[1] ** 2)) / d
        cx = p1[0] + ux
        cy = p1[1] + uy
        r = np.hypot(ux, uy)
        # Skip degenerate / unrealistic radii — real trunks: 1 cm to 60 cm radius
        if r > max_radius_m or r < 0.01:
            continue
        # Count inliers
        residuals = np.abs(np.hypot(xy[:, 0] - cx, xy[:, 1] - cy) - r)
        inliers = int((residuals < inlier_tolerance).sum())
        # Ties are common - many samples of 3 points describe near-identical
        # circles - and taking the first one made the result depend on draw
        # order. Break them on total residual, which does not.
        residual_sum = float(residuals.sum())
        if inliers > best_inliers or (inliers == best_inliers and residual_sum < best_residual):
            best_inliers = inliers
            best_residual = residual_sum
            best = (cx, cy, r)

    if best_inliers >= 3:
        # Refit on the consensus set. Without this the returned radius is the
        # circumcircle of the 3 sampled points - three points out of hundreds
        # decide the answer, so a different seed gives a different DBH. Measured
        # over 12 Demol trees x 8 seeds, that spread averaged 1.545 cm against a
        # reported cohort MAE of 1.167 cm: the noise was wider than the error it
        # was being judged by. Refitting is the standard final RANSAC step
        # (Fischler & Bolles 1981); sampling only has to find the inliers.
        cx, cy, r = best
        residuals = np.abs(np.hypot(xy[:, 0] - cx, xy[:, 1] - cy) - r)
        consensus = xy[residuals < inlier_tolerance]
        refined = _algebraic_circle_fit(consensus)
        if refined is not None and 0.01 <= refined[2] <= max_radius_m:
            # Accept only on evidence. The algebraic fit is biased when the
            # points cover a short arc, which is the normal TLS case - a scanner
            # sees one side of a trunk - and it answers such a set with an
            # enormous circle. Taking it on trust turned one tree into a 92 cm
            # DBH error on seed 2. Keeping it only when it explains at least as
            # many points means the refit can sharpen the estimate but never
            # replace a good one with a worse one.
            refined_residuals = np.abs(
                np.hypot(xy[:, 0] - refined[0], xy[:, 1] - refined[1]) - refined[2]
            )
            refined_inliers = int((refined_residuals < inlier_tolerance).sum())
            if refined_inliers >= best_inliers:
                best = refined
                best_inliers = refined_inliers

    return best[0], best[1], best[2], best_inliers / max(n, 1)


def _algebraic_circle_fit(xy: np.ndarray) -> tuple[float, float, float] | None:
    """Least-squares circle through all given points (Kasa). Closed form.

    Minimises Σ(x² + y² + Dx + Ey + F)², which is linear in D, E, F, so there
    is no iteration and no randomness. Returns None when the points are
    collinear or too few, leaving the caller's RANSAC estimate in place.
    """
    if len(xy) < 3:
        return None
    x, y = xy[:, 0], xy[:, 1]
    a = np.column_stack([x, y, np.ones(len(xy))])
    b = x**2 + y**2
    try:
        sol, *_ = np.linalg.lstsq(a, b, rcond=None)
    except np.linalg.LinAlgError:
        return None
    cx, cy = sol[0] / 2.0, sol[1] / 2.0
    disc = sol[2] + cx**2 + cy**2
    if not np.isfinite(disc) or disc <= 0:
        return None
    return float(cx), float(cy), float(np.sqrt(disc))


def _circles_by_chance(n: int, k: int, radius: float, inlier_tolerance: float) -> float:
    """Circles of this radius expected to hold k of n points that have no circle.

    The points are taken as scattered over the smallest clump of wood that could
    hold the circle, so its tolerance band covers a known share of them. Every
    three points define a circle, and one holding k points is defined by C(k, 3)
    of those threes, so dividing by that counts each circle once.
    """
    band_share = 4.0 * radius * inlier_tolerance / (radius + inlier_tolerance) ** 2
    # Binomial P(at least k - 3 of the n - 3 points that did not define it).
    in_band = bdtrc(k - 4, n - 3, band_share)
    return float(math.comb(n, 3) / math.comb(k, 3) * in_band)


def _circle_is_supported(
    xy: np.ndarray,
    circle: tuple[float, float, float],
    *,
    inlier_tolerance: float = 0.02,
) -> bool:
    """Whether the points are evidence of this circle, or would fit one anyway.

    Two things fit a circle without being a stem, and each gets its own question.

    Scatter. A few points nearly always lie near some circle. The count must be
    one that scattered points reach less often than MAX_FALSE_CIRCLE_RATE. How
    many that takes follows from the radius: a 2 cm band is most of a thin stem
    and little of a wide one.

    A straight piece of wood. Within the tolerance a short arc and a straight
    branch are the same shape, so the circle counts only if one unbroken run of
    points goes further round it than a straight piece could. A gap longer than
    that ends the run, since it could hide the same straight piece.

    Then enough of the stem must have been seen to size it: MIN_SEEN_ARC_DEG.
    """
    cx, cy, radius = circle
    dx, dy = xy[:, 0] - cx, xy[:, 1] - cy
    on_circle = np.abs(np.hypot(dx, dy) - radius) < inlier_tolerance
    k = int(on_circle.sum())
    if k < 4 or radius <= inlier_tolerance:
        return False

    if _circles_by_chance(len(xy), k, radius, inlier_tolerance) > MAX_FALSE_CIRCLE_RATE:
        return False

    straight = 2.0 * math.atan2(
        2.0 * math.sqrt(radius * inlier_tolerance), radius - inlier_tolerance
    )
    angles = np.sort(np.arctan2(dy[on_circle], dx[on_circle]))
    most = math.ceil(SEEN_SHARE * k)
    twice_round = np.concatenate([angles, angles + 2.0 * math.pi])
    seen = (twice_round[most - 1 : most - 1 + k] - angles).min()
    if seen < math.radians(MIN_SEEN_ARC_DEG):
        return False
    gaps = np.diff(angles, append=angles[0] + 2.0 * math.pi)
    breaks = np.flatnonzero(gaps > straight)
    if len(breaks) == 0:
        return True
    starts, ends = angles[(breaks + 1) % k], angles[np.roll(breaks, -1)]
    runs = (ends - starts) % (2.0 * math.pi)
    return bool(runs.max() > straight)


@dataclass(frozen=True)
class _StemCircle:
    """A circle through a breast-height slice, and how far to believe it."""

    cx: float
    cy: float
    radius: float
    #: Share of the slice within the tolerance of the circle.
    explained: float
    #: Half-width of the 95% interval on the radius, out-of-roundness included.
    margin: float


def _closest_circle(
    xy: np.ndarray,
    *,
    n_iterations: int,
    inlier_tolerance: float,
    max_radius_m: float,
    rng: np.random.Generator,
) -> tuple[float, float, float] | None:
    """The sampled circle that lies closest to the points.

    Closest, not fullest. The tolerance is several times the scatter of a clean
    scan, so on an arc many circles hold the same number of points and the count
    picks among them by which stray twigs they also catch. Squared distance, cut
    off at the tolerance, tells them apart (MSAC; Torr & Zisserman 2000).
    """
    n = len(xy)
    picks = rng.integers(0, [n, n - 1, n - 2], (n_iterations, 3))
    # Three different points: step over the ones already taken, lowest first.
    picks[:, 1] += picks[:, 1] >= picks[:, 0]
    low, high = np.sort(picks[:, :2], axis=1).T
    picks[:, 2] += picks[:, 2] >= low
    picks[:, 2] += picks[:, 2] >= high

    p1 = xy[picks[:, 0]]
    a, b = xy[picks[:, 1]] - p1, xy[picks[:, 2]] - p1
    d = 2.0 * (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
    bent = np.abs(d) > 1e-9
    p1, a, b, d = p1[bent], a[bent], b[bent], d[bent]
    aa, bb = (a * a).sum(axis=1), (b * b).sum(axis=1)
    offset = np.column_stack([b[:, 1] * aa - a[:, 1] * bb, a[:, 0] * bb - b[:, 0] * aa])
    offset /= d[:, None]
    radius = np.hypot(offset[:, 0], offset[:, 1])
    usable = (radius >= 0.01) & (radius <= max_radius_m)
    if not usable.any():
        return None
    centre, radius = (p1 + offset)[usable], radius[usable]

    cost = np.zeros(len(radius))
    # In blocks, so a dense slice does not need points x circles in memory.
    for start in range(0, n, 4096):
        block = xy[start : start + 4096, None, :] - centre
        distance = np.abs(np.hypot(block[:, :, 0], block[:, :, 1]) - radius)
        cost += (np.minimum(distance, inlier_tolerance) ** 2).sum(axis=0)
    best = int(np.argmin(cost))
    return float(centre[best, 0]), float(centre[best, 1]), float(radius[best])


def _refit_on_own_scatter(
    xy: np.ndarray, circle: tuple[float, float, float], inlier_tolerance: float
) -> tuple[float, float, float, float] | None:
    """Least-squares circle from a starting one, and the margin on its radius.

    Each point counts by how far off it is compared with the others (Tukey's
    biweight on the slice's own scatter), so a twig inside the tolerance but well
    off the bark stops pulling. The margin comes from the same weights and the
    residuals themselves, with no noise level assumed, and from how much a stem
    ASSUMED_OUT_OF_ROUND would shift this fit: nothing when it is seen all round,
    9% of the diameter when it is seen from one side.
    """
    cx, cy, radius = circle
    weights, jacobian, residual = np.empty(0), np.empty((0, 3)), np.empty(0)
    normal = np.eye(3)
    for _ in range(50):
        dx, dy = xy[:, 0] - cx, xy[:, 1] - cy
        distance = np.maximum(np.hypot(dx, dy), 1e-9)
        residual = distance - radius
        near = np.abs(residual) < inlier_tolerance
        if int(near.sum()) < 5:
            return None
        # A perfect synthetic circle has no scatter; a millimetre keeps it finite.
        scatter = max(1.4826 * float(np.median(np.abs(residual[near]))), 0.001)
        scaled = residual / (4.685 * scatter)
        weights = np.where(near & (np.abs(scaled) < 1.0), (1.0 - scaled**2) ** 2, 0.0)
        jacobian = np.column_stack([dx / distance, dy / distance, np.ones(len(xy))])
        normal = jacobian.T @ (weights[:, None] * jacobian)
        try:
            step = np.linalg.solve(normal, jacobian.T @ (weights * residual))
        except np.linalg.LinAlgError:
            return None
        cx, cy, radius = cx + step[0], cy + step[1], radius + step[2]
        if not math.isfinite(radius) or not 0.005 < radius < 50.0:
            return None
        if float(np.abs(step).max()) < 1e-6:
            break
    used = int((weights > 0).sum())
    if used < 5:
        return None
    spread = jacobian.T @ (((weights * residual) ** 2)[:, None] * jacobian)
    try:
        inverse = np.linalg.inv(normal)
    except np.linalg.LinAlgError:
        return None
    variance = float((inverse @ spread @ inverse)[2, 2]) * used / (used - 3)
    scatter_margin = float(stdtrit(used - 3, 0.975)) * math.sqrt(max(variance, 0.0))
    # An oval is a circle plus a wave of two periods. Worst way round, and to first
    # order: half an ellipse that far out of round reads up to 15% past this.
    seen = jacobian[weights > 0]
    ux, uy = seen[:, 0], seen[:, 1]
    per_point = np.linalg.pinv(seen)[2]
    wave = math.hypot(float(per_point @ (ux**2 - uy**2)), float(per_point @ (2.0 * ux * uy)))
    oval_margin = ASSUMED_OUT_OF_ROUND / 2.0 * radius * wave
    return float(cx), float(cy), float(radius), math.hypot(scatter_margin, oval_margin)


def _fit_stem_circle(
    xy: np.ndarray,
    *,
    seed: int,
    n_iterations: int = 500,
    inlier_tolerance: float = 0.02,
    max_radius_m: float = 0.6,
) -> tuple[_StemCircle | None, bool]:
    """The best circle for a breast-height slice, and whether to report it.

    The circle comes back even when refused, so that what was refused can be
    measured. None means the slice holds no circle at all.
    """
    # Near the origin, or map coordinates eat the precision of the squares.
    origin = np.median(xy, axis=0)
    local = xy - origin
    start = _closest_circle(
        local,
        n_iterations=n_iterations,
        inlier_tolerance=inlier_tolerance,
        max_radius_m=max_radius_m,
        rng=np.random.default_rng(seed),
    )
    if start is None:
        return None, False
    refit = _refit_on_own_scatter(local, start, inlier_tolerance)
    cx, cy, radius, margin = refit if refit is not None else (*start, math.inf)
    distance = np.abs(np.hypot(local[:, 0] - cx, local[:, 1] - cy) - radius)
    circle = _StemCircle(
        cx=cx + float(origin[0]),
        cy=cy + float(origin[1]),
        radius=radius,
        explained=float((distance < inlier_tolerance).mean()),
        margin=margin,
    )
    reportable = (
        radius <= max_radius_m
        and 200.0 * margin <= MAX_DBH_MARGIN_CM
        and _circle_is_supported(local, (cx, cy, radius), inlier_tolerance=inlier_tolerance)
    )
    return circle, reportable


def _stem_anchor(xy: np.ndarray, window_m: float) -> np.ndarray:
    """Where to look for the stem in a slice that may hold more than one.

    The median sits inside a stem only while most of the slice is that stem. With
    two trunks in one segment it falls in the gap between them, and the strays
    there are easy to fit. So the median stands whenever at least half the slice
    is near it, which is any single stem that fits the window; otherwise the
    window holding the most points is used, centred the same way.
    """
    median = np.median(xy, axis=0)
    if 2 * int((np.hypot(*(xy - median).T) < window_m).sum()) >= len(xy):
        return median
    # Candidate centres on a coarse grid, so a dense slice costs no more to search.
    cell = window_m / 4.0
    candidates = (np.unique(np.floor(xy / cell), axis=0) + 0.5) * cell
    points = cKDTree(xy)
    counts = points.query_ball_point(candidates, window_m, return_length=True)
    members = points.query_ball_point(candidates[int(np.argmax(counts))], window_m)
    return np.median(xy[members], axis=0)


def measure_dbh(
    wood_points: np.ndarray,
    *,
    target_height_m: float = 1.3,
    slice_thickness_m: float = 0.3,
    seed: int = 0,
) -> tuple[float, float]:
    """Measure DBH via circle fit on a horizontal slice at breast height.

    Args:
        wood_points: (N, 3) array, Z already normalized so 0 = ground
        target_height_m: Sampling height (default 1.3 m = breast height)
        slice_thickness_m: Total slice thickness (±half)
        seed: RNG seed, so the same slice always gives the same circle

    Returns:
        (dbh_cm, fit_quality 0-1). The quality is the share of points the circle
        explains, or 0.0 when the points do not settle how big the circle is.
    """
    if wood_points.ndim != 2 or wood_points.shape[1] != 3:
        raise ValueError(f"Expected (N, 3) array, got {wood_points.shape}")

    half = slice_thickness_m / 2.0
    slice_mask = (
        (wood_points[:, 2] >= target_height_m - half)
        & (wood_points[:, 2] <= target_height_m + half)
    )
    slice_xy = wood_points[slice_mask, :2]
    if len(slice_xy) < 5:
        return 0.0, 0.0

    def fit_near(anchor: np.ndarray) -> tuple[float, float]:
        near_mask = np.hypot(slice_xy[:, 0] - anchor[0], slice_xy[:, 1] - anchor[1]) < 1.0
        xy = slice_xy[near_mask] if int(near_mask.sum()) >= 5 else slice_xy
        circle, reportable = _fit_stem_circle(xy, seed=seed)
        if circle is None:
            return 0.0, 0.0
        return circle.radius, circle.explained if reportable else 0.0

    # If several real trunks were merged into this "tree", the slice has several
    # clusters. Keep the points within 1 m of one of them before fitting.
    median_xy = np.median(slice_xy, axis=0)
    anchor = _stem_anchor(slice_xy, 1.0)
    radius_m, inlier_ratio = fit_near(anchor)
    if inlier_ratio < MIN_DBH_FIT_QUALITY and not np.array_equal(anchor, median_xy):
        # No stem there either. A trunk wider than the window does this, since its
        # middle is as empty as a gap. Keep the reading at the median, refused.
        radius_m, inlier_ratio = fit_near(median_xy)[0], 0.0
    dbh_cm = radius_m * 2.0 * 100.0  # m → cm, diameter = 2r
    # Final sanity clip (real trunks rarely exceed 120 cm DBH at breast height
    # for the species in scope) — protects downstream allometric.
    dbh_cm = float(np.clip(dbh_cm, 0.0, 120.0))
    return dbh_cm, float(inlier_ratio)


#: Returns that may hang above a tree without being part of it, and how much
#: empty height has to lie under them. A bird or a multipath echo is one or two
#: points; GROUND_RANK in ground_classification.py allows for as many below.
MAX_STRAY_TOP_POINTS = 2
MIN_STRAY_GAP_M = 2.0


def measure_height(points: np.ndarray) -> float:
    """Return the height of the tree's top above ground, in meters.

    The top is the highest point, unless that is one or two returns floating
    over the rest of the tree. The empty stretch under them has to be at least
    MIN_STRAY_GAP_M and wider than any other in the tree, so the thin tip of a
    sparsely scanned tree is not taken for one.
    """
    if len(points) == 0:
        return 0.0
    z = np.sort(points[:, 2])
    gaps = np.diff(z)
    strays = min(MAX_STRAY_TOP_POINTS, len(gaps) - 1)
    for below in range(len(gaps) - strays, len(gaps)):
        if gaps[below] >= MIN_STRAY_GAP_M and gaps[below] > gaps[:below].max():
            return float(z[below])
    return float(z[-1])


@dataclass(frozen=True)
class DbhCandidate:
    """Unclipped horizontal-circle candidate, without a reporting verdict."""

    dbh_cm: float | None
    fit_quality: float | None
    center_xy_m: tuple[float, float] | None
    residual_median_m: float | None
    slice_indices: np.ndarray
    reason: str | None


def measure_dbh_candidate(
    wood_points: np.ndarray,
    *,
    datum_m: float,
    target_height_m: float = 1.3,
    slice_thickness_m: float = 0.3,
    max_radius_m: float = 2.0,
    n_iterations: int = 500,
    inlier_tolerance_m: float = 0.02,
    seed: int = 0,
) -> DbhCandidate:
    """Fit the declared breast-height slice; bounds are numerical search policy.

    Unlike measure_dbh, this does not clip or choose a spatial cluster. Its
    caller must judge morphology, applicability and reporting/QC separately.
    As there, fit_quality is 0.0 when the points do not settle the circle's size.
    Slice indices address wood_points, not the original uploaded file.
    """
    if wood_points.ndim != 2 or wood_points.shape[1] != 3 or not np.isfinite(wood_points).all():
        raise ValueError("Expected finite (N, 3) wood points")
    if any(not math.isfinite(v) for v in (datum_m, target_height_m, slice_thickness_m,
                                        max_radius_m, inlier_tolerance_m)):
        raise ValueError("Nonfinite fitting parameter")
    if target_height_m <= 0 or slice_thickness_m <= 0 or max_radius_m < 0.01 or inlier_tolerance_m <= 0:
        raise ValueError("Invalid fitting parameter")
    if isinstance(n_iterations, bool) or not isinstance(n_iterations, int) or not 1 <= n_iterations <= 10000:
        raise ValueError("Invalid fitting iteration budget")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 9007199254740991:
        raise ValueError("Invalid fitting seed")
    with np.errstate(over="ignore", invalid="ignore"):
        heights = wood_points[:, 2] - datum_m
    indices = np.flatnonzero(np.abs(heights - target_height_m) <= slice_thickness_m / 2)
    indices.setflags(write=False)

    def unavailable(reason: str) -> DbhCandidate:
        return DbhCandidate(None, None, None, None, indices, reason)

    if not np.isfinite(heights).all():
        return unavailable("NUMERIC_RANGE_UNSUPPORTED")
    if len(indices) < 5:
        return unavailable("INSUFFICIENT_BREAST_HEIGHT_SUPPORT")
    xy = wood_points[indices, :2]
    # Remove XY offsets locally to keep algebraic refinement well conditioned.
    origin = xy[0]
    with np.errstate(over="ignore", invalid="ignore"):
        centered = xy - origin
    if not np.isfinite(centered).all() or np.max(np.abs(centered)) > 1e6:
        return unavailable("NUMERIC_RANGE_UNSUPPORTED")
    circle, reportable = _fit_stem_circle(
        centered, seed=seed, n_iterations=n_iterations,
        inlier_tolerance=inlier_tolerance_m, max_radius_m=max_radius_m,
    )
    if circle is None:
        return unavailable("NO_CIRCLE_MODEL")
    cx, cy, radius = circle.cx, circle.cy, circle.radius
    quality = circle.explained if reportable else 0.0
    residual = np.abs(np.hypot(centered[:, 0] - cx, centered[:, 1] - cy) - radius)
    return DbhCandidate(
        dbh_cm=float(200 * radius), fit_quality=float(quality),
        center_xy_m=(float(cx + origin[0]), float(cy + origin[1])),
        residual_median_m=float(np.median(residual)), slice_indices=indices, reason=None,
    )


def estimate_volume_taper(
    dbh_cm: float,
    height_m: float,
    *,
    form_factor: float = DEFAULT_FORM_FACTOR,
) -> float:
    """Stem volume via taper equation: V = (π/4) × DBH² × H × form_factor.

    Returns volume in m³.
    """
    if dbh_cm <= 0 or height_m <= 0:
        return 0.0
    dbh_m = dbh_cm / 100.0
    return float(np.pi / 4.0 * dbh_m**2 * height_m * form_factor)


def estimate_volume_sectional(
    wood_points: np.ndarray,
    *,
    slice_thickness_m: float = 0.3,
    min_points_per_slice: int = 8,
    max_radius_m: float = 0.6,
    cluster_radius_m: float = 1.0,
    seed: int = 0,
) -> tuple[float, int]:
    """Sectional (stacked-cylinder) stem volume — TreeQSM-style.

    Slice the wood points into horizontal height bins, fit a robust circle to
    each bin to recover its radius, and sum the cylinder volumes
    ``V = Σ π · r_i² · Δh``. This follows the real taper profile up the stem
    instead of collapsing it into a single form factor, and so is markedly more
    accurate on tapered trees (cf. Raumonen et al. 2013).

    Args:
        wood_points: (N, 3) wood-only points, Z normalized so 0 = ground
        slice_thickness_m: vertical bin height (Δh)
        min_points_per_slice: skip bins with fewer points than this
        max_radius_m: maximum plausible trunk radius (passed to the circle fit)
        cluster_radius_m: keep only points within this distance of the slice
            median, so a single trunk is fitted even if stray branch points share
            the bin
        seed: RNG seed for the RANSAC circle fits (reproducible)

    Returns:
        (volume_m3, n_cylinders) — n_cylinders is the number of slices that
        produced a valid circle fit.
    """
    if wood_points.ndim != 2 or wood_points.shape[1] != 3:
        raise ValueError(f"Expected (N, 3) array, got {wood_points.shape}")
    if len(wood_points) == 0:
        return 0.0, 0

    z = wood_points[:, 2]
    z_min, z_max = float(z.min()), float(z.max())
    if z_max - z_min < slice_thickness_m:
        return 0.0, 0

    rng = np.random.default_rng(seed)
    edges = np.arange(z_min, z_max + slice_thickness_m, slice_thickness_m)
    volume = 0.0
    n_cyl = 0
    for lo, hi in pairwise(edges):
        mask = (z >= lo) & (z < hi)
        if int(mask.sum()) < min_points_per_slice:
            continue
        xy = wood_points[mask, :2]
        # Keep the densest cluster only → fit a single trunk per slice
        median_xy = np.median(xy, axis=0)
        near = np.hypot(xy[:, 0] - median_xy[0], xy[:, 1] - median_xy[1]) < cluster_radius_m
        if int(near.sum()) >= min_points_per_slice:
            xy = xy[near]
        _, _, r, _ = _ransac_circle_fit(xy, max_radius_m=max_radius_m, rng=rng)
        if r > 0:
            volume += float(np.pi * r * r * (hi - lo))
            n_cyl += 1
    return volume, n_cyl


# --- Stem tracking ---------------------------------------------------------
#
# How far a slice's centre may sit from where the slice below predicts it. A
# stem leans and sways; it does not teleport. Generous enough for a bent trunk,
# tight enough that a branch two metres out is not mistaken for it.
MAX_AXIS_SHIFT_PER_SLICE_M = 0.10
#: A stem tapers. Allowing a little growth absorbs noise and buttress flare;
#: allowing a lot lets the first branch whorl become the trunk.
MAX_RADIUS_GROWTH = 1.15
#: Consecutive unusable slices before the stem is declared finished. One bad
#: slice is an occlusion; three in a row is the crown.
CROWN_BASE_PATIENCE = 3
#: A slice's circle must explain at least this much of what it was given.
MIN_SLICE_FIT_QUALITY = 0.30


@dataclass
class StemProfile:
    """The stem as a stack of measured discs, and where it stopped being one."""

    volume_m3: float
    n_cylinders: int
    #: Height above ground where tracking gave up — the crown base, in effect.
    crown_base_m: float
    #: Radius at each accepted slice, bottom to top, in metres.
    radii_m: list[float]
    #: Fraction of the tree's height that was successfully tracked.
    tracked_fraction: float


def track_stem(
    wood_points: np.ndarray,
    *,
    slice_thickness_m: float = 0.3,
    min_points_per_slice: int = 8,
    max_radius_m: float = 0.6,
    seed: int = 0,
) -> StemProfile:
    """Follow one stem upward and integrate it, stopping where it becomes crown.

    ``estimate_volume_sectional`` fits each slice independently and sums
    everything. Measured on real TLS that overestimates harvested stem volume by
    4.5x to 19x — 934% MAPE against the taper equation's 11%.

    The radius profiles say exactly why, and it is not what the code used to
    claim. On FEXC1, taped radius 13.7 cm, the slices read 18, 14, 13, 13, 12,
    12, 11, 9, 9, 8 cm from the ground to 13.5 m: an excellent taper, tracking
    the truth to within a centimetre or two. Then 15.0 m reads 59 cm, and 18.0 m
    reads 53. The stem is measured well; the crown is measured as a stem.

    Better wood/leaf separation cannot fix this, because branches *are* wood. No
    classifier removes them. What is missing is the knowledge that a stem is one
    connected, roughly vertical, tapering thing:

    * its centre moves a little between slices, never metres
    * its radius shrinks going up, give or take noise
    * it ends, and above that end the tree is a crown, not a wider trunk

    So this starts at the base where the stem is unambiguous, and walks up
    predicting each slice from the one below. A slice that disagrees is not
    integrated, and enough disagreement in a row means the stem has finished.
    """
    if wood_points.ndim != 2 or wood_points.shape[1] != 3:
        raise ValueError(f"Expected (N, 3) array, got {wood_points.shape}")
    if len(wood_points) == 0:
        return StemProfile(0.0, 0, 0.0, [], 0.0)

    z = wood_points[:, 2]
    z_min, z_max = float(z.min()), float(z.max())
    tree_height = z_max - z_min
    if tree_height < slice_thickness_m:
        return StemProfile(0.0, 0, 0.0, [], 0.0)

    rng = np.random.default_rng(seed)
    edges = np.arange(z_min, z_max + slice_thickness_m, slice_thickness_m)

    centre: tuple[float, float] | None = None
    last_radius: float | None = None
    volume = 0.0
    radii: list[float] = []
    misses = 0
    crown_base = z_max

    for lo, hi in pairwise(edges):
        mask = (z >= lo) & (z < hi)
        if int(mask.sum()) < min_points_per_slice:
            misses += 1
            if last_radius is not None and misses >= CROWN_BASE_PATIENCE:
                crown_base = lo
                break
            continue

        xy = wood_points[mask, :2]
        if centre is None:
            # The first slice has nothing below it to be predicted from, so the
            # densest cluster is the best available guess at which blob is stem.
            window = max_radius_m
            anchor = _stem_anchor(xy, window)
        else:
            anchor = np.array(centre)
            # Look only where the stem can plausibly be. Three radii out covers
            # lean and noise; it does not reach the next branch over.
            window = max(3.0 * (last_radius or max_radius_m), 0.15)

        near = np.hypot(xy[:, 0] - anchor[0], xy[:, 1] - anchor[1]) <= window
        if int(near.sum()) < min_points_per_slice:
            misses += 1
            if last_radius is not None and misses >= CROWN_BASE_PATIENCE:
                crown_base = lo
                break
            continue

        cx, cy, r, quality = _ransac_circle_fit(
            xy[near], max_radius_m=max_radius_m, rng=rng
        )

        plausible = (
            r > 0
            and quality >= MIN_SLICE_FIT_QUALITY
            and (last_radius is None or r <= last_radius * MAX_RADIUS_GROWTH)
            and (
                centre is None
                or math.hypot(cx - centre[0], cy - centre[1]) <= MAX_AXIS_SHIFT_PER_SLICE_M
            )
        )
        if not plausible:
            misses += 1
            if last_radius is not None and misses >= CROWN_BASE_PATIENCE:
                crown_base = lo
                break
            continue

        misses = 0
        centre = (cx, cy)
        last_radius = r
        radii.append(r)
        volume += float(np.pi * r * r * (hi - lo))

    tracked = (crown_base - z_min) / tree_height if tree_height > 0 else 0.0
    return StemProfile(
        volume_m3=volume,
        n_cylinders=len(radii),
        crown_base_m=float(crown_base - z_min),
        radii_m=radii,
        tracked_fraction=float(min(max(tracked, 0.0), 1.0)),
    )


def compute_qsm(
    wood_points: np.ndarray,
    *,
    seed: int = 0,
) -> QsmResult:
    """Compute DBH + height + volume for one tree from its wood points.

    Args:
        wood_points: (N, 3) wood-only points, height-normalized

    Returns:
        QsmResult with DBH (cm), height (m), volumes (m³), fit quality.
    """
    if len(wood_points) == 0:
        return QsmResult(0.0, 0.0, 0.0, 0.0, 0.0, 0, 0.0)

    dbh_cm, fit_q = measure_dbh(wood_points, seed=seed)
    height_m = measure_height(wood_points)

    # Stem volume is measured, not assumed, whenever the stem can be followed.
    #
    # track_stem walks the trunk upward disc by disc and integrates what it
    # finds, so unlike the taper equation it has no constant fitted to any
    # cohort. On the 17 Demol trees checked it reaches 12.3% MAPE against
    # harvested stem volume, next to 11.1% for the taper equation whose form
    # factor was fitted to those same trees — a method with nothing fitted,
    # matching one that was, is the stronger of the two.
    #
    # That is the reason to prefer it, and it is not about this cohort. The form
    # factor is derived from four temperate genera and would have to be
    # re-derived from a destructive tropical harvest before it could be trusted
    # in the forests this product is aimed at. A measurement carries no such
    # debt.
    profile = track_stem(wood_points, seed=seed)
    tracked = profile.n_cylinders >= MIN_TRACKED_CYLINDERS and profile.volume_m3 > 0
    if tracked:
        stem_vol = profile.volume_m3
        n_cylinders = profile.n_cylinders
    else:
        # Too sparse or too short to follow — a young tree, a heavily occluded
        # scan. The taper equation needs only DBH and height, so it still
        # answers. n_cylinders stays 1 to mark which route produced this.
        stem_vol = estimate_volume_taper(dbh_cm, height_m, form_factor=STEM_FORM_FACTOR)
        n_cylinders = 1

    # Whole-tree volume stays with the taper equation, and the two quantities
    # come from different routes on purpose.
    #
    # Tracking the stem beats the taper equation at the stem — 12.7% MAPE
    # against harvested stem volume, with nothing fitted. Multiplying that stem
    # by a crown factor to reach a whole tree does not: 17.7% against 10.5% for
    # the taper equation, because the crown expansion amplifies the stem's error
    # and adds its own, while the total form factor was calibrated against
    # whole-tree volume directly.
    #
    # Which is the honest summary of where this pipeline stands: the stem can be
    # measured now, and the crown still cannot be measured at all. Nothing here
    # models a branch.
    #
    # Branch volume is therefore the residual — what the whole tree is estimated
    # to be, less what the stem was measured to be. On the reference trees the
    # tracked stem never exceeded the estimated total, and their ratio averaged
    # 0.708 against a harvested 0.672, so the decomposition holds together.
    # How much of the crown can be traced back to the trunk at all. A
    # diagnostic, not an input: the skeleton's volume is exact on synthetic
    # cylinders and 1490% out on real crowns, because branches in a real crown
    # cannot be told apart at this point density. See pipeline/skeleton.py.
    crown_points = wood_points[wood_points[:, 2] > profile.crown_base_m]
    crown_resolved: float | None = None
    if len(crown_points) >= 50:
        from pipeline.skeleton import trace_crown

        crown_resolved = trace_crown(
            crown_points,
            root_xyz=np.array(
                [
                    float(crown_points[:, 0].mean()),
                    float(crown_points[:, 1].mean()),
                    float(crown_points[:, 2].min()),
                ]
            ),
        ).traced_point_fraction

    total_vol = estimate_volume_taper(dbh_cm, height_m, form_factor=TOTAL_TREE_FORM_FACTOR)
    if total_vol > stem_vol:
        branches_vol = total_vol - stem_vol
    else:
        # The measured stem came out larger than the equation's whole tree,
        # which means this trunk is nothing like the shape that equation
        # describes — a near-cylinder, a pollard, a stem measured through
        # a fixture rather than a forest.
        #
        # Clamping the difference at zero would answer "this tree has no crown",
        # which is never true and never checked. Trust the measurement and
        # expand it by the cohort ratio instead. Rare in practice: across 21
        # reference trees the tracked stem never exceeded the estimated total.
        branches_vol = stem_vol * CROWN_EXPANSION
        total_vol = stem_vol + branches_vol
    return QsmResult(
        dbh_cm=dbh_cm,
        height_m=height_m,
        stem_volume_m3=stem_vol,
        branches_volume_m3=branches_vol,
        total_volume_m3=stem_vol + branches_vol,
        n_cylinders=n_cylinders,
        model_quality=fit_q,
        crown_resolved_fraction=crown_resolved,
    )
