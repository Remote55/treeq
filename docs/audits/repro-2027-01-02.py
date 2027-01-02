"""Re-derive every measurement in 2027-01-02-full-review.md.

Read-only: nothing here edits the pipeline, the evidence or the cohorts.

Usage (from services/ml, with its venv; each part takes about a minute or less):
    python ../../docs/audits/repro-2027-01-02.py dbh-demol
    python ../../docs/audits/repro-2027-01-02.py dbh-cameroon
    python ../../docs/audits/repro-2027-01-02.py single-upload
    python ../../docs/audits/repro-2027-01-02.py rubber
    python ../../docs/audits/repro-2027-01-02.py reader

And from services/api, with its venv:
    python ../../docs/audits/repro-2027-01-02.py body-limit
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
ML = REPO / "services" / "ml"
RUBBER = REPO / "apps" / "web" / "public" / "demo" / "RUBBER_plot_1.ply"


def _errors(pairs: list[tuple[float, float]]) -> dict[str, Any]:
    if not pairs:
        return {"n": 0}
    errors = [measured - truth for measured, truth in pairs]
    absolute = [abs(e) for e in errors]
    return {
        "n": len(pairs),
        "mae_cm": round(sum(absolute) / len(absolute), 3),
        "bias_cm": round(sum(errors) / len(errors), 3),
        "worst_cm": round(max(absolute), 2),
    }


def dbh(cohort_name: str) -> dict[str, Any]:
    """Shipped DBH against the Run v2 candidate, on the published protocol's clouds."""
    import numpy as np
    from pipeline import qsm
    from pipeline.wood_leaf_separation import WoodLeafSegmenter

    if cohort_name == "demol":
        import derive_demol_evidence as derive
        from pipeline.demol_eval import load_demol_cohort
        from training.evidence_protocol import EXPECTED_SECTIONS

        protocol = EXPECTED_SECTIONS["demol"]
        cohort = load_demol_cohort(
            derive.COHORT,
            max_points=protocol["max_points"],
            sample_seed=protocol["sampling_seed"],
            expected_tree_ids=list(protocol["tree_ids"]),
        )
    else:
        import derive_cameroon_evidence as derive
        from pipeline.cameroon_eval import load_cameroon_cohort

        cohort = load_cameroon_cohort(
            derive.ARCHIVE,
            derive.GROUND_TRUTH_CSV,
            max_points=derive.MAX_POINTS,
            sample_seed=derive.SAMPLE_SEED,
        )

    gate = qsm.MIN_DBH_FIT_QUALITY
    segmenter = WoodLeafSegmenter(backend="tlsep")
    shipped, ungated, percentile, lowest = [], [], [], []
    for tree in cohort:
        points = np.asarray(tree.points, dtype=float)
        wood = np.ascontiguousarray(points[np.asarray(segmenter.segment(points)) == 0])
        legacy = qsm.compute_qsm(wood, seed=0)
        if legacy.dbh_cm > 0:
            ungated.append((legacy.dbh_cm, tree.gt_dbh_cm))
            if legacy.model_quality >= gate:
                shipped.append((legacy.dbh_cm, tree.gt_dbh_cm))
        z = points[:, 2]
        for rows, datum in ((percentile, float(np.percentile(z, 1))), (lowest, float(z.min()))):
            found = qsm.measure_dbh_candidate(wood, datum_m=datum)
            if found.dbh_cm and (found.fit_quality or 0) >= gate and found.dbh_cm <= 120:
                rows.append((found.dbh_cm, tree.gt_dbh_cm))
    return {
        "trees": len(cohort),
        "shipped_gated": _errors(shipped),
        "shipped_ungated": _errors(ungated),
        "run_v2_first_percentile_datum": _errors(percentile),
        "run_v2_if_datum_were_lowest_point": _errors(lowest),
    }


def single_upload() -> dict[str, Any]:
    """What a user gets for one real tree: the API's plot path against single_tree.py."""
    import derive_demol_evidence as derive
    import numpy as np
    from pipeline import demol_eval, qsm
    from pipeline.main import process_points
    from pipeline.single_tree import estimate_ground_datum, measure_single_tree
    from pipeline.wood_leaf_separation import WoodLeafSegmenter

    root = Path(derive.COHORT)
    truth = demol_eval._read_ground_truth(root / demol_eval._CSV_NAME)
    files = demol_eval._point_file_map(root / demol_eval._POINT_DIR)
    names = sorted(files)[::4][:16]
    plot_reported, single, v2, v2_ground = 0, [], [], []
    lift = []
    for name in names:
        points = demol_eval._load_xyz(files[name], max_points=200_000, sample_seed=0)
        taped = truth[name][0]
        plot_reported += bool(process_points(points).trees)
        result = measure_single_tree(points)
        if result.dbh_cm is not None:
            single.append((result.dbh_cm, taped))
        z = points[:, 2]
        wood = points[np.asarray(WoodLeafSegmenter(backend="tlsep").segment(points)) == 0]
        first = float(np.percentile(z, 1))
        lift.append(first - float(z.min()))
        for rows, datum in ((v2, first), (v2_ground, float(estimate_ground_datum(z)))):
            found = qsm.measure_dbh_candidate(wood, datum_m=datum)
            if found.dbh_cm and (found.fit_quality or 0) >= qsm.MIN_DBH_FIT_QUALITY:
                rows.append((found.dbh_cm, taped))
    return {
        "trees": len(names),
        "plot_path_reported_a_tree": plot_reported,
        "single_tree_module": _errors(single),
        "run_v2_first_percentile_datum": _errors(v2),
        "run_v2_with_estimate_ground_datum": _errors(v2_ground),
        "median_first_percentile_lift_m": round(float(np.median(lift)), 3),
    }


def rubber() -> dict[str, Any]:
    """Stages 1-4 and the plot total on the labelled plot the site already ships."""
    import numpy as np
    from pipeline import (
        canopy_height_model,
        ground_classification,
        height_normalization,
        qsm,
    )
    from pipeline import tree_segmentation as segmentation
    from pipeline.main import process_points
    from pipeline.wood_leaf_separation import segment_wood_leaf

    raw = RUBBER.read_bytes()
    start = raw.index(b"end_header") + len(b"end_header\n")
    count = int(re.search(rb"element vertex (\d+)", raw[:start])[1])
    layout = [("x", "<f8"), ("y", "<f8"), ("z", "<f8"), ("tree", "<f4"), ("semantic", "<f4")]
    table = np.frombuffer(raw, dtype=layout, count=count, offset=start)
    keep = np.sort(np.random.default_rng(0).choice(count, 200_000, replace=False))
    table = table[keep]
    points = np.c_[table["x"], table["y"], table["z"]].astype(float)
    reference, is_ground = table["tree"].astype(int), table["semantic"] == 1
    reference_ids = [int(i) for i in np.unique(reference) if i > 0]

    ground = ground_classification.classify_ground_array(points)
    normalized = height_normalization.normalize_height_array(points, ground)
    chm, transform = canopy_height_model.compute_chm_array(
        normalized, resolution=0.5, min_height=0.5
    )
    labels = segmentation.watershed_segmentation(chm, min_height=3.0, min_distance=5)
    found = segmentation.assign_points_to_trees(normalized, labels, transform, min_height=0.2)
    segments = [int(i) for i in np.unique(found) if i > 0]
    matched, details = 0, []
    for segment in segments:
        inside = found == segment
        best = max(
            float((inside & (reference == r)).sum() / (inside | (reference == r)).sum())
            for r in reference_ids
        )
        matched += best >= 0.5
        cloud = normalized[inside]
        wood = cloud[np.asarray(segment_wood_leaf(cloud)) == 0]
        at_breast = wood[np.abs(wood[:, 2] - 1.3) <= 0.15][:, :2]
        centre = np.median(at_breast, axis=0)
        near = int((np.hypot(*(at_breast - centre).T) < 1.0).sum())
        fitted, quality = qsm.measure_dbh(wood, seed=segment)
        details.append(
            {
                "segment": segment,
                "best_iou": round(best, 2),
                "reference_trees_over_5pct": [
                    int(r)
                    for r, n in Counter(reference[inside].tolist()).most_common()
                    if r > 0 and n > 0.05 * inside.sum()
                ],
                "breast_height_wood_points": len(at_breast),
                "points_actually_fitted": near,
                "dbh_cm": round(fitted, 1),
                "fit_quality": round(quality, 2),
            }
        )
    result = process_points(points)
    return {
        "reference_trees": len(reference_ids),
        "ground_precision": round(float((ground & is_ground).sum() / ground.sum()), 3),
        "ground_recall": round(float((ground & is_ground).sum() / is_ground.sum()), 3),
        "segments": len(segments),
        "matched_iou_50": matched,
        "itd_recall": round(matched / len(reference_ids), 2),
        "itd_f1": round(2 * matched / (len(segments) + len(reference_ids)), 2),
        "segment_details": details,
        "reported": [
            {"dbh_cm": t.dbh_cm, "height_m": t.height_m, "co2eq_kg": t.co2eq_kg}
            for t in result.trees
        ],
        "reported_total_co2eq_kg": result.summary["total_co2eq_kg"],
    }


def reader() -> dict[str, Any]:
    """Which real files the Run v2 reader accepts."""
    import tempfile

    from pipeline.io.point_cloud import (
        PointCloudInputError,
        ReadLimits,
        read_point_cloud,
    )

    bundle = REPO / "docs/audits/2026-10-07-s5-local-synthetic-run-bundle.json"
    request = json.loads(bundle.read_text(encoding="utf-8"))["report"]["request"]
    limits = ReadLimits(100 * 1024 * 1024, 65536, 4096, 2_000_000, 20_000)
    xyz = "property float x\nproperty float y\nproperty float z\n"
    head = "ply\nformat ascii 1.0\n"
    normals = "property float nx\nproperty float ny\nproperty float nz\n"
    made = {
        "ascii + intensity": head + "element vertex 1\n" + xyz
        + "property float scalar_Intensity\nend_header\n0 0 0 1\n",
        "ascii + normals": head + "element vertex 1\n" + xyz + normals
        + "end_header\n0 0 0 0 0 1\n",
        "ascii + empty comment line": head + "comment\nelement vertex 1\n" + xyz
        + "end_header\n0 0 0\n",
    }

    def verdict(path: Path) -> str:
        try:
            read_point_cloud(path, request, limits=limits, seed=0)
        except PointCloudInputError as error:
            return error.code
        return "ACCEPTED"

    demo = REPO / "apps/web/public/demo"
    out = {p.name: verdict(p) for p in sorted(demo.glob("*.ply"))}
    fixture = REPO / "docs/audits/fixtures/2026-10-07-s5-synthetic-cylinder.ply"
    out[fixture.name] = verdict(fixture)
    with tempfile.TemporaryDirectory() as folder:
        for name, text in made.items():
            path = Path(folder) / "made.ply"
            path.write_text(text, newline="\n", encoding="ascii")
            out[name] = verdict(path)
    return out


def body_limit() -> dict[str, Any]:
    """Bytes the public analyze route takes in before refusing an oversize upload."""
    from app.core.config import settings
    from app.main import app

    settings.TREEQ_DEMO_MAX_UPLOAD_SIZE_MB = 1
    offered = 60_000_000
    boundary = b"XX"
    first = (
        b"--" + boundary + b'\r\nContent-Disposition: form-data; name="file"; '
        b'filename="a.ply"\r\nContent-Type: application/octet-stream\r\n\r\n'
    )
    state: dict[str, Any] = {"taken": 0, "step": 0, "status": None}

    async def receive() -> dict[str, Any]:
        if state["step"] == 0:
            state["step"] = 1
            return {"type": "http.request", "body": first, "more_body": True}
        if state["taken"] < offered:
            state["taken"] += 65536
            return {"type": "http.request", "body": b"0" * 65536, "more_body": True}
        if state["step"] == 1:
            state["step"] = 2
            return {"type": "http.request", "body": b"\r\n--XX--\r\n", "more_body": False}
        await asyncio.sleep(3600)
        raise AssertionError("unreachable")

    async def send(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            state["status"] = message["status"]

    path = "/api/v1/upload/analyze"
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
        "path": path, "raw_path": path.encode(), "query_string": b"", "scheme": "http",
        "server": ("test", 80), "client": ("192.0.2.1", 1),
        "headers": [(b"host", b"test"),
                    (b"content-type", b"multipart/form-data; boundary=" + boundary)],
    }
    asyncio.run(app(scope, receive, send))
    return {
        "configured_cap_bytes": settings.TREEQ_DEMO_MAX_UPLOAD_SIZE_BYTES,
        "bytes_taken_before_refusal": state["taken"],
        "status": state["status"],
    }


COMMANDS = {
    "dbh-demol": lambda: dbh("demol"),
    "dbh-cameroon": lambda: dbh("cameroon"),
    "single-upload": single_upload,
    "rubber": rubber,
    "reader": reader,
    "body-limit": body_limit,
}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        raise SystemExit(__doc__)
    sys.path[:0] = [str(ML), str(ML / "scripts"), str(REPO / "services" / "api")]
    print(json.dumps({sys.argv[1]: COMMANDS[sys.argv[1]]()}, indent=2))
