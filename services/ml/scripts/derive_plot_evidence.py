"""Score stages 1-5 on the FOR-instance V2 test plots and write the evidence.

    python scripts/derive_plot_evidence.py --download   # 660 MB, hash-checked
    python scripts/derive_plot_evidence.py              # evaluate and write
    python scripts/derive_plot_evidence.py --check      # re-derive and compare

The rules are in docs/ml/PLOT_EVALUATION_PROTOCOL.md. The clouds stay in
data/raw/, which git ignores; only counts and scores are written.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ML_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ML_ROOT.parent.parent
sys.path.insert(0, str(ML_ROOT))

from pipeline import plot_eval  # noqa: E402

EVIDENCE = REPO_ROOT / "docs" / "evidence" / "plot_for_instance"
DATASET = EVIDENCE / "dataset.json"
RESULT = EVIDENCE / "result.json"
#: Overridable so a clean worktree can be scored without a second 660 MB copy.
DATA = Path(
    os.environ.get("TREEQ_PLOT_DATA", ML_ROOT / "data" / "raw" / "for_instance_v2")
)


def _files() -> list[dict[str, Any]]:
    return json.loads(DATASET.read_text(encoding="utf-8"))["files"]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def download() -> None:
    import httpx

    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    DATA.mkdir(parents=True, exist_ok=True)
    base = f"{dataset['source']}/resolve/{dataset['revision']}/{dataset['folder']}/"
    with httpx.Client(follow_redirects=True, timeout=120.0) as client:
        for item in dataset["files"]:
            target = DATA / item["name"]
            if target.is_file() and _sha256(target) == item["sha256"]:
                continue
            partial = target.with_suffix(".part")
            with client.stream("GET", base + item["name"]) as response, partial.open("wb") as out:
                response.raise_for_status()
                for block in response.iter_bytes(1 << 20):
                    out.write(block)
            if _sha256(partial) != item["sha256"]:
                partial.unlink()
                raise SystemExit(f"{item['name']}: the download does not match its recorded hash")
            os.replace(partial, target)
            print(f"ok {item['name']}", flush=True)


def _collection(name: str) -> str:
    return "NIBIO_MLS" if name.startswith("NIBIO_MLS") else name.split("_")[0]


def evaluate_plot(name: str) -> dict[str, Any]:
    plot = plot_eval.read_labelled_plot(DATA / name)
    run = plot_eval.run_shipped_pipeline(plot.points)
    trees = plot_eval.score_trees(run.segment, plot.tree_id, plot.semantic, plot.points[:, 2])
    single = {row["segment"] for row in trees["trees"] if row["segment"] is not None}
    return {
        "file": name,
        "collection": _collection(name),
        "source_points": plot.source_points,
        "analysed_points": len(plot.points),
        "ground": plot_eval.score_ground(run.ground, plot.semantic),
        "detection": trees,
        "wood_leaf": plot_eval.score_wood_leaf(plot.points, plot.tree_id, plot.semantic),
        "reported_trees": len(run.reported),
        "reported_trees_matching_one_reference": sum(s in single for s in run.reported),
        # Listed one by one: a count alone once hid a 118 cm reading of a thin stem.
        "reported_diameters_cm": {str(s): round(d, 2) for s, d in run.reported.items()},
        "excluded_trees": len(run.excluded),
    }


def _ratio(numerator: float, denominator: float) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _detection(plots: list[dict[str, Any]]) -> dict[str, Any]:
    matched = sum(p["detection"]["matched"] for p in plots)
    segments = sum(p["detection"]["segments"] for p in plots)
    reference = sum(p["detection"]["reference_trees"] for p in plots)
    return {
        "plots": len(plots),
        "reference_trees": reference,
        "segments": segments,
        "matched": matched,
        "precision": _ratio(matched, segments),
        "recall": _ratio(matched, reference),
        "f1": _ratio(2 * matched, segments + reference),
    }


def _wood_leaf(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def ious(row: dict[str, Any]) -> tuple[float, float, float]:
        wood, leaf = row["wood_and_wood"] + row["wood_as_leaf"], row["leaf_and_leaf"] + row["leaf_as_wood"]
        return (
            row["wood_and_wood"] / (wood + row["leaf_as_wood"]) if wood + row["leaf_as_wood"] else 0.0,
            row["leaf_and_leaf"] / (leaf + row["wood_as_leaf"]) if leaf + row["wood_as_leaf"] else 0.0,
            wood / (wood + leaf),
        )

    keys = ("wood_and_wood", "leaf_as_wood", "wood_as_leaf", "leaf_and_leaf")
    pooled = ious({key: sum(row[key] for row in rows) for key in keys})
    both = [r for r in rows if r["wood_and_wood"] + r["wood_as_leaf"] and r["leaf_and_leaf"] + r["leaf_as_wood"]]
    per_tree = [ious(row) for row in both]
    return {
        "trees": len(rows),
        "trees_with_both_classes": len(both),
        "pooled_wood_iou": round(pooled[0], 4),
        "pooled_leaf_iou": round(pooled[1], 4),
        "pooled_wood_iou_if_all_called_wood": round(pooled[2], 4),
        "mean_wood_iou": _ratio(sum(r[0] for r in per_tree), len(per_tree)),
        "mean_leaf_iou": _ratio(sum(r[1] for r in per_tree), len(per_tree)),
        "mean_wood_iou_if_all_called_wood": _ratio(sum(r[2] for r in per_tree), len(per_tree)),
    }


def summarise(plots: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for plot in plots:
        groups[plot["collection"]].append(plot)
    ground = {k: sum(p["ground"][k] for p in plots) for k in ("tp", "fp", "fn")}
    trees = [tree for plot in plots for tree in plot["detection"]["trees"]]
    bands = {}
    for low, high in plot_eval.EXTENT_BANDS_M:
        inside = [t for t in trees if low <= t["extent_m"] < high]
        name = f"{low:g}_to_{high:g}_m" if high != float("inf") else f"{low:g}_m_and_over"
        found = sum(t["segment"] is not None for t in inside)
        bands[name] = {"trees": len(inside), "matched": found, "recall": _ratio(found, len(inside))}
    reported = sum(p["reported_trees"] for p in plots)
    clean = sum(p["reported_trees_matching_one_reference"] for p in plots)
    wood = {name: [r for p in group for r in p["wood_leaf"]] for name, group in groups.items()}
    return {
        "ground": {
            "precision": _ratio(ground["tp"], ground["tp"] + ground["fp"]),
            "recall": _ratio(ground["tp"], ground["tp"] + ground["fn"]),
            "iou": _ratio(ground["tp"], sum(ground.values())),
        },
        "detection": _detection(plots),
        "detection_by_collection": {n: _detection(g) for n, g in sorted(groups.items())},
        "recall_by_visible_extent": bands,
        "reference_trees_too_sparse_to_score": sum(
            p["detection"]["reference_trees_too_sparse"] for p in plots
        ),
        "wood_leaf": _wood_leaf([row for rows in wood.values() for row in rows]),
        "wood_leaf_by_collection": {n: _wood_leaf(r) for n, r in sorted(wood.items()) if r},
        "reported": {
            "trees_given_a_diameter": reported,
            "of_which_match_one_reference_tree": clean,
            "share": _ratio(clean, reported),
            "trees_excluded": sum(p["excluded_trees"] for p in plots),
        },
    }


def derive(workers: int) -> dict[str, Any]:
    names = []
    for item in _files():
        path = DATA / item["name"]
        if not path.is_file() or _sha256(path) != item["sha256"]:
            raise SystemExit(f"{item['name']} is missing or altered; run with --download")
        names.append(item["name"])
    with ProcessPoolExecutor(max_workers=workers) as pool:
        plots = list(pool.map(evaluate_plot, names))
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", "services/ml/pipeline"],
        cwd=REPO_ROOT, check=True, capture_output=True, text=True,
    ).stdout.strip()
    return {
        "schema_version": "1",
        "protocol": "docs/ml/PLOT_EVALUATION_PROTOCOL.md",
        "dataset_sha256": _sha256(DATASET),
        "evaluated_commit": commit,
        "pipeline_dirty": bool(dirty),
        "metrics": summarise(plots),
        "plots": plots,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path, default=RESULT)
    args = parser.parse_args()
    if args.download:
        download()
        return 0
    result = derive(args.workers)
    if args.check:
        published = json.loads(RESULT.read_text(encoding="utf-8"))
        same = published["metrics"] == result["metrics"]
        print("ok" if same else "the published plot evidence no longer reproduces")
        return 0 if same else 1
    args.output.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result["metrics"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
