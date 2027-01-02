"""Choose how trees are told apart, on the FOR-instance V2 development plots only.

    python scripts/develop_tree_detection.py --download       # 761 MB, hash-checked
    python scripts/develop_tree_detection.py --seconds 80     # repeat until it writes

Every variant runs on every plot through the pipeline's own functions. Finished
plots are kept beside the data, so the work can be done in short sittings. The
last sitting writes docs/evidence/plot_for_instance/development.json, which is
where the numbers in docs/ml/TREE_DETECTION.md come from.

The 29 test plots are the exam and are never read here: this script only opens
names listed in dataset-dev.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from typing import Any
from unittest import mock

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

import numpy as np  # noqa: E402
from scipy.ndimage import gaussian_filter  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402
from skimage.feature import peak_local_max  # noqa: E402
from skimage.segmentation import watershed  # noqa: E402

from pipeline import (  # noqa: E402
    canopy_height_model,
    ground_classification,
    height_normalization,
    plot_eval,
    tree_segmentation,
)
from scripts import derive_plot_evidence as evidence  # noqa: E402

DATASET = evidence.EVIDENCE / "dataset-dev.json"
RESULT = evidence.EVIDENCE / "development.json"
DATA = Path(
    os.environ.get("TREEQ_PLOT_DEV_DATA", ML_ROOT / "data" / "raw" / "for_instance_v2_dev")
)
#: Single trees of known identity, for the cost of splitting one crown in two.
ISOLATED = Path(os.environ.get("TREEQ_ISOLATED_DATA", ML_ROOT / "data" / "raw"))

FINAL = "stems and tops"
#: name: (ground filter on, method, settings). The first rows take the shipped
#: method apart one change at a time; the last ones move one constant each.
VARIANTS: dict[str, tuple[bool, str, dict[str, Any]]] = {
    "before": (False, "shipped_watershed", {"min_distance": 5}),
    "before, edge treetops kept": (False, "shipped_watershed", {"min_distance": 5, "edge": True}),
    "before, no closing": (False, "shipped_watershed", {"min_distance": 5, "closing": 0}),
    "before, 1 m spacing": (False, "shipped_watershed", {"min_distance": 2}),
    "before, edge and 1 m spacing": (False, "shipped_watershed", {"min_distance": 2, "edge": True}),
    "before, ground filter": (True, "shipped_watershed", {"min_distance": 5}),
    "stems and tops, no ground filter": (False, "segment_trees", {}),
    "watershed 1 m": (True, "shipped_watershed", {"min_distance": 2, "edge": True}),
    "watershed 1 m, smoothed": (True, "window_watershed", {"base": 1.0, "per_m": 0.0}),
    "watershed 0.5 m + 5% of height": (True, "window_watershed", {"base": 0.5, "per_m": 0.05}),
    "watershed 1 m + 5% of height": (True, "window_watershed", {"base": 1.0, "per_m": 0.05}),
    "stems only": (True, "segment_trees", {"tops": False}),
    FINAL: (True, "segment_trees", {}),
    "prominence 0.15": (True, "segment_trees", {"STEM_PROMINENCE": 0.15}),
    "prominence 0.25": (True, "segment_trees", {"STEM_PROMINENCE": 0.25}),
    "prominence 0.3": (True, "segment_trees", {"STEM_PROMINENCE": 0.3}),
    "stem radius 0.25 m": (True, "segment_trees", {"STEM_RADIUS_M": 0.25}),
    "stem radius 0.4 m": (True, "segment_trees", {"STEM_RADIUS_M": 0.4}),
    "stem band to 4 m": (True, "segment_trees", {"STEM_BAND_M": (0.5, 4.0)}),
    "stem band to 6 m": (True, "segment_trees", {"STEM_BAND_M": (0.5, 6.0)}),
    "sideways x2": (True, "segment_trees", {"SIDEWAYS_STRETCH": 2.0}),
    "sideways x4": (True, "segment_trees", {"SIDEWAYS_STRETCH": 4.0}),
    "12 neighbours": (True, "segment_trees", {"NEIGHBOURS": 12}),
    "0.3 m nodes": (True, "segment_trees", {"NODE_SIZE_M": 0.3}),
    "top radius 1 m + 5%": (True, "segment_trees", {"TOP_RADIUS_PER_HEIGHT": 0.05}),
    "top radius 1 m + 15%": (True, "segment_trees", {"TOP_RADIUS_PER_HEIGHT": 0.15}),
}


def _shipped_watershed(
    points: np.ndarray, *, min_distance: int, edge: bool = False, closing: int = 2
) -> np.ndarray:
    """The pipeline's former stages 3 and 4, with the settings main.py used."""
    chm, transform = canopy_height_model.compute_chm_array(
        points, resolution=0.5, min_height=0.5, closing_size=closing
    )
    peaks = partial(peak_local_max, exclude_border=False) if edge else peak_local_max
    with mock.patch.object(tree_segmentation, "peak_local_max", peaks):
        labels = tree_segmentation.watershed_segmentation(
            chm, min_height=3.0, min_distance=min_distance
        )
    return tree_segmentation.assign_points_to_trees(points, labels, transform, min_height=0.2)


def _window_watershed(points: np.ndarray, *, base: float, per_m: float) -> np.ndarray:
    """A watershed whose treetop spacing may grow with height, as lidR offers."""
    chm, transform = canopy_height_model.compute_chm_array(points, resolution=0.5, min_height=0.5)
    surface = np.nan_to_num(chm)
    smooth = gaussian_filter(surface, 0.5)  # 0.25 m, in 0.5 m cells
    row, column = np.nonzero(surface >= 3.0)
    height = smooth[row, column]
    near = cKDTree(np.column_stack([row, column]) * 0.5)
    windows = near.query_ball_point(near.data, base + per_m * height)
    markers = np.zeros(surface.shape, dtype=np.int32)
    count = 0
    for i, window in enumerate(windows):
        if height[window].max() <= height[i]:
            count += 1
            markers[row[i], column[i]] = count
    labels = watershed(-smooth, markers=markers, mask=surface >= 3.0)
    return tree_segmentation.assign_points_to_trees(points, labels, transform, min_height=0.2)


def _segment_trees(points: np.ndarray, *, tops: bool = True, **constants: Any) -> np.ndarray:
    patches = dict(constants)
    if not tops:
        patches["_find_tops"] = lambda nodes, min_height: np.zeros((0, 3))
    with mock.patch.multiple(tree_segmentation, **patches) if patches else nullcontext():
        return tree_segmentation.segment_trees(points, min_height=0.2)


METHODS = {
    "shipped_watershed": _shipped_watershed,
    "window_watershed": _window_watershed,
    "segment_trees": _segment_trees,
}


def _normalise(points: np.ndarray, filtered: bool) -> tuple[np.ndarray, np.ndarray]:
    unfiltered = mock.patch.object(
        ground_classification,
        "_stands_off_the_ground",
        lambda cells, backed: np.zeros(len(cells), dtype=bool),
    )
    with nullcontext() if filtered else unfiltered:
        ground = ground_classification.classify_ground_array(points)
    return ground, height_normalization.normalize_height_array(points, ground)


def _height_errors(plot: plot_eval.LabelledPlot, normalised: np.ndarray) -> list[int]:
    """Tree points whose height is more than 1 m off the labelled ground, of all."""
    ground = plot.semantic == plot_eval.GROUND
    if ground.sum() < 50:
        return [0, 0]
    labelled = height_normalization.normalize_height_array(plot.points, ground)
    tree = np.isin(plot.semantic, (plot_eval.WOOD, plot_eval.LEAF))
    wrong = np.abs(labelled[:, 2] - normalised[:, 2]) > 1.0
    return [int((wrong & tree).sum()), int(tree.sum())]


def evaluate_plot(name: str) -> dict[str, Any]:
    plot = plot_eval.read_labelled_plot(DATA / name)
    row: dict[str, Any] = {"file": name, "collection": evidence._collection(name)}
    normalised = {}
    for filtered in (False, True):
        key = "ground_filtered" if filtered else "ground_before"
        ground, normalised[filtered] = _normalise(plot.points, filtered)
        row[key] = plot_eval.score_ground(ground, plot.semantic)
        row[key]["height_wrong_of"] = _height_errors(plot, normalised[filtered])
    scores = {}
    for variant, (filtered, method, settings) in VARIANTS.items():
        segment = METHODS[method](normalised[filtered], **settings)
        result = plot_eval.score_trees(segment, plot.tree_id, plot.semantic, plot.points[:, 2])
        scores[variant] = [result["matched"], result["segments"], result["reference_trees"]]
        if variant in ("before", FINAL):
            row[f"trees_{'before' if variant == 'before' else 'final'}"] = [
                [tree["extent_m"], tree["segment"] is not None] for tree in result["trees"]
            ]
    return {**row, "scores": scores}


def _f1(counts: list[int]) -> float:
    matched, segments, reference = counts
    return 2 * matched / max(segments + reference, 1)


def _by_collection(rows: list[dict[str, Any]], variant: str) -> dict[str, list[int]]:
    total: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for row in rows:
        total[row["collection"]] = [
            a + b for a, b in zip(total[row["collection"]], row["scores"][variant], strict=True)
        ]
    return dict(sorted(total.items()))


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def leave_one_collection_out(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pick on eight collections, score on the ninth, nine times."""
    candidates = [name for name, (filtered, _, _) in VARIANTS.items() if filtered]
    f1 = {
        name: {c: _f1(n) for c, n in _by_collection(rows, name).items()} for name in candidates
    }
    table = []
    for held_out in f1[FINAL]:
        def on_the_rest(name: str, held_out: str = held_out) -> float:
            return round(_mean([v for c, v in f1[name].items() if c != held_out]), 6)

        # Ties go to FINAL: a setting only the held-out collection uses cannot be
        # chosen from the others, and FINAL holds the value picked before that.
        chosen = max(candidates, key=lambda name: (on_the_rest(name), name == FINAL))
        table.append({
            "held_out": held_out,
            "chosen_on_the_rest": chosen,
            "f1_on_the_rest": round(on_the_rest(chosen), 4),
            "f1_held_out": round(f1[chosen][held_out], 4),
            "final_f1_held_out": round(f1[FINAL][held_out], 4),
        })
    return table


def _detection(counts: list[int]) -> dict[str, Any]:
    matched, segments, reference = counts
    return {
        "reference_trees": reference,
        "segments": segments,
        "matched": matched,
        "precision": round(matched / max(segments, 1), 4),
        "recall": round(matched / max(reference, 1), 4),
        "f1": round(_f1(counts), 4),
    }


def _bands(rows: list[dict[str, Any]], key: str) -> dict[str, list[int]]:
    trees = [tree for row in rows for tree in row[key]]
    return {
        f"{low:g} to {high:g} m": [
            sum(found for extent, found in trees if low <= extent < high),
            sum(low <= extent < high for extent, _ in trees),
        ]
        for low, high in plot_eval.EXTENT_BANDS_M
    }


def _ground(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    out = {}
    for collection in sorted({row["collection"] for row in rows}):
        mine = [row[key] for row in rows if row["collection"] == collection]
        tp, fp, fn = (sum(row[k] for row in mine) for k in ("tp", "fp", "fn"))
        wrong, of = (sum(row["height_wrong_of"][i] for row in mine) for i in (0, 1))
        if of:
            out[collection] = {
                "ground_iou": round(tp / (tp + fp + fn), 4),
                "tree_points_over_1m_off": round(wrong / of, 4),
            }
    return out


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    variants = {}
    for name in VARIANTS:
        groups = _by_collection(rows, name)
        scores = [_f1(counts) for counts in groups.values()]
        variants[name] = {
            "mean_f1": round(_mean(scores), 4),
            "lowest_f1": round(min(scores), 4),
            "highest_f1": round(max(scores), 4),
            "pooled": _detection([sum(column) for column in zip(*groups.values(), strict=True)]),
            "by_collection": {c: _detection(counts) for c, counts in groups.items()},
        }
    folds = leave_one_collection_out(rows)
    return {
        "plots": len(rows),
        "final": FINAL,
        "variants": variants,
        "leave_one_collection_out": {
            "mean_f1_held_out": round(_mean([fold["f1_held_out"] for fold in folds]), 4),
            "folds": folds,
        },
        "recall_by_visible_extent_found_of": {
            "before": _bands(rows, "trees_before"), "final": _bands(rows, "trees_final")
        },
        "ground": {
            "before": _ground(rows, "ground_before"), "filtered": _ground(rows, "ground_filtered")
        },
    }


def _isolated_tree(job: tuple[str, Path]) -> dict[str, Any] | None:
    """Stand one scanned tree on flat ground and count the pieces it comes back in."""
    from pipeline.cameroon_eval import _load_cloud

    cohort, path = job
    tree, _ = _load_cloud(path, max_points=100_000, sample_seed=0)
    tree = tree - [*np.median(tree[:, :2], axis=0), tree[:, 2].min()]
    low, high = tree[:, :2].min(axis=0) - 4, tree[:, :2].max(axis=0) + 4
    if (high - low).max() > 80:
        return None  # Cameroon ID_60 holds a corrupt x column 2,455 km wide.
    rng = np.random.default_rng(5)
    count = min(int(np.prod(high - low) * 40), 100_000)
    sheet = np.column_stack([rng.uniform(low, high, (count, 2)), rng.normal(0, 0.02, count)])
    points = np.vstack([sheet, tree])
    row: dict[str, Any] = {"cohort": cohort, "tree": path.stem}
    for name in ("before", "watershed 1 m", FINAL):
        filtered, method, settings = VARIANTS[name]
        _, normalised = _normalise(points, filtered)
        pieces = np.bincount(METHODS[method](normalised, **settings)[count:])[1:]
        row[name] = [int((pieces > 0).sum()), round(float(pieces.max(initial=0) / len(tree)), 4)]
    return row


def isolated_trees(pool: ProcessPoolExecutor) -> dict[str, Any]:
    jobs = [("Demol", p) for p in sorted(
        (ISOLATED / "zenodo_belgium" / "pointclouds" / "pointclouds_clean").glob("*.txt")
    )]
    jobs += [("Cameroon", p) for p in sorted(
        (ISOLATED / "dryad_cameroon" / "Trees" / "Points_clouds").glob("ID_*/*")
    )]
    rows = [row for row in pool.map(_isolated_tree, jobs) if row]
    return {
        cohort: {
            name: {
                "trees": len(mine),
                "returned_as_exactly_one": sum(row[name][0] == 1 for row in mine),
                "not_found": sum(row[name][0] == 0 for row in mine),
                "mean_pieces": round(_mean([row[name][0] for row in mine]), 2),
                "ninety_percent_in_one_piece": sum(row[name][1] >= 0.9 for row in mine),
            }
            for name in ("before", "watershed 1 m", FINAL)
        }
        for cohort in ("Demol", "Cameroon")
        if (mine := [row for row in rows if row["cohort"] == cohort])
    }


def _code_version() -> str:
    """Kept results are only reused by the code that made them."""
    digest = hashlib.sha256(json.dumps(VARIANTS).encode())
    for module in (
        canopy_height_model, ground_classification, height_normalization, plot_eval,
        tree_segmentation,
    ):
        digest.update(Path(module.__file__).read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()[:12]


def _print(result: dict[str, Any]) -> None:
    for name, row in result["variants"].items():
        print(
            f"{name:34s} mean F1 {row['mean_f1']:.3f} "
            f"({row['lowest_f1']:.2f}-{row['highest_f1']:.2f})  pooled P "
            f"{row['pooled']['precision']:.2f} R {row['pooled']['recall']:.2f} "
            f"F1 {row['pooled']['f1']:.3f}"
        )
    for fold in result["leave_one_collection_out"]["folds"]:
        print(json.dumps(fold))
    print("held-out mean F1", result["leave_one_collection_out"]["mean_f1_held_out"])


def score_at_full_density(name: str) -> tuple[str, list[int], list[int]]:
    """What the product's thinning to 200,000 points costs the final method."""
    scores = []
    for limit in (plot_eval.MAX_POINTS, 1_000_000):
        plot = plot_eval.read_labelled_plot(DATA / name, max_points=limit)
        segment = tree_segmentation.segment_trees(_normalise(plot.points, True)[1])
        found = plot_eval.score_trees(segment, plot.tree_id, plot.semantic, plot.points[:, 2])
        scores.append([found["matched"], found["segments"], found["reference_trees"]])
    return evidence._collection(name), scores[0], scores[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--seconds", type=float, default=1e9, help="start no plot after this long")
    parser.add_argument("--density", metavar="COLLECTION",
                        help="only compare 200,000 points with 1,000,000 on one collection")
    args = parser.parse_args()
    if args.download:
        evidence.DATASET, evidence.DATA = DATASET, DATA
        evidence.download()
        return 0

    started = time.monotonic()
    names = [item["name"] for item in json.loads(DATASET.read_text(encoding="utf-8"))["files"]]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        if args.density:
            mine = [name for name in names if evidence._collection(name) == args.density]
            rows = list(pool.map(score_at_full_density, mine))
            for i, limit in ((1, "200,000"), (2, "1,000,000")):
                counts = [sum(column) for column in zip(*(row[i] for row in rows), strict=True)]
                print(args.density, limit, json.dumps(_detection(counts)))
            return 0

        kept = DATA / "_scores" / _code_version()
        kept.mkdir(parents=True, exist_ok=True)
        todo = [name for name in names if not (kept / f"{name}.json").is_file()]
        running: dict[Any, str] = {}
        while running or (todo and time.monotonic() - started < args.seconds):
            while todo and len(running) < args.workers and (
                time.monotonic() - started < args.seconds
            ):
                name = todo.pop(0)
                running[pool.submit(evaluate_plot, name)] = name
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                text = json.dumps(future.result())
                (kept / f"{running.pop(future)}.json").write_text(text, encoding="utf-8")
        if todo:
            print(f"{len(names) - len(todo)} of {len(names)} plots done; run again to go on")
            return 1
        rows = [json.loads((kept / f"{name}.json").read_text(encoding="utf-8")) for name in names]
        result = {
            "schema_version": "1",
            "document": "docs/ml/TREE_DETECTION.md",
            "dataset_sha256": evidence._sha256(DATASET),
            **summarise(rows),
            "isolated_trees": isolated_trees(pool),
        }
    _print(result)
    RESULT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
