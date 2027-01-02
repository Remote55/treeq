"""Measure both felled cohorts the way an uploaded file is measured.

    python scripts/derive_upload_evidence.py            # write the artefact
    python scripts/derive_upload_evidence.py --check    # fail if it has drifted

derive_demol_evidence.py and derive_cameroon_evidence.py call the measuring
stage directly, on 20,000 points a tree, so that two wood/leaf methods could be
compared. An upload keeps up to 200,000 and goes through `process_points`, and
the two do not give the same error. This is the one a user meets.

Each tree goes through as a single-tree file and again as a plot, because
nothing stops a user choosing the wrong one. Needs both cohorts in data/raw/
(not in git) and takes about seven minutes.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ML_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ML_ROOT.parent.parent
sys.path.insert(0, str(ML_ROOT))

ARTEFACT = REPO_ROOT / "docs" / "evidence" / "upload_path" / "result.json"
MAX_POINTS = 200_000
MODES = ("single_tree", "plot")
MEASURED = ("dbh_cm", "height_m", "volume_m3")


def _measure(job: tuple[str, str, Any, dict[str, float]]) -> dict[str, Any]:
    from pipeline.main import process_points

    cohort, tree_id, points, truth = job
    row: dict[str, Any] = {"cohort": cohort, "tree_id": tree_id, "truth": truth}
    for mode in MODES:
        trees = process_points(points, input_mode=mode).trees
        row[mode] = [{name: float(getattr(t, name)) for name in MEASURED} for t in trees]
    return row


def _jobs() -> list[tuple[str, str, Any, dict[str, float]]]:
    from pipeline.cameroon_eval import load_cameroon_cohort
    from pipeline.demol_eval import load_demol_cohort
    from scripts.derive_cameroon_evidence import ARCHIVE, GROUND_TRUTH_CSV
    from scripts.derive_demol_evidence import COHORT

    cohorts = {
        "demol_65": load_demol_cohort(
            COHORT, max_points=MAX_POINTS, sample_seed=0, formal=False
        ),
        "cameroon_61": load_cameroon_cohort(
            ARCHIVE, GROUND_TRUTH_CSV, max_points=MAX_POINTS, sample_seed=0
        ),
    }
    return [
        (name, str(t.tree_id), t.points, {m: float(getattr(t, f"gt_{m}")) for m in MEASURED})
        for name, trees in cohorts.items()
        for t in trees
    ]


def _errors(rows: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    """A file that came back as one tree is scored. Any other count is not."""
    one = [(row["truth"], row[mode][0]) for row in rows if len(row[mode]) == 1]
    off = {m: [abs(found[m] - truth[m]) for truth, found in one] for m in MEASURED}
    volume_pct = [100 * abs(f["volume_m3"] / t["volume_m3"] - 1) for t, f in one]
    return {
        "files": len(rows),
        "reported_as_one_tree": len(one),
        "reported_as_several": sum(len(row[mode]) > 1 for row in rows),
        "dbh_mae_cm": round(statistics.fmean(off["dbh_cm"]), 6),
        "dbh_median_abs_cm": round(statistics.median(off["dbh_cm"]), 6),
        "dbh_worst_abs_cm": round(max(off["dbh_cm"]), 6),
        "height_mae_m": round(statistics.fmean(off["height_m"]), 6),
        "volume_mape_pct": round(statistics.fmean(volume_pct), 6),
    }


def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    metrics: dict[str, Any] = {}
    for name in ("demol_65", "cameroon_61"):
        cohort = [row for row in rows if row["cohort"] == name]
        both = [row for row in cohort if all(len(row[mode]) == 1 for mode in MODES)]
        metrics[name] = {mode: _errors(cohort, mode) for mode in MODES}
        metrics[name]["reported_by_both"] = {
            "trees": len(both),
            **{f"{mode}_dbh_mae_cm": _errors(both, mode)["dbh_mae_cm"] for mode in MODES},
        }
    return metrics


def derive() -> dict[str, Any]:
    from pipeline.main import PIPELINE_VERSION

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=REPO_ROOT, check=True, capture_output=True, text=True
        ).stdout.strip()

    with ProcessPoolExecutor(2) as pool:
        rows = list(pool.map(_measure, _jobs()))
    return {
        "schema_version": "1",
        "protocol": {
            "entry_point": "pipeline.main.process_points",
            "max_points": MAX_POINTS,
            "sample_seed": 0,
            "pipeline_version": PIPELINE_VERSION,
        },
        "derivation": {
            "commit": git("rev-parse", "HEAD"),
            "dirty": bool(git("status", "--porcelain", "--untracked-files=normal")),
        },
        "metrics": score(rows),
        "per_tree": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check

    fresh = derive()
    if check:
        recorded = json.loads(ARTEFACT.read_text(encoding="utf-8"))
        same = all(recorded[key] == fresh[key] for key in ("protocol", "metrics", "per_tree"))
        print("reproduces" if same else "no longer reproduces")
        return 0 if same else 1
    ARTEFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTEFACT.write_bytes((json.dumps(fresh, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    print(json.dumps(fresh["metrics"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
