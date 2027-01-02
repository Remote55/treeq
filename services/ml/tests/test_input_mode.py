"""One tree or a whole plot: the caller says which, and the result records it.

measure_single_tree existed for months with no way to reach it. The CLI, the API
and the web all called the plot path, which reported nothing for 16 of 16 real
single-tree scans. These tests hold the connection, and hold plot mode still
while it is made.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from click.testing import CliRunner

from pipeline import (
    allometric,
    canopy_height_model,
    ground_classification,
    height_normalization,
    qsm,
    synthetic,
    tree_segmentation,
    wood_leaf_separation,
)
from pipeline.main import cli, process_point_cloud, process_points
from pipeline.ply_export import read_segmented_ply, write_xyz_ply
from pipeline.single_tree import measure_single_tree

ML_ROOT = Path(__file__).resolve().parents[1]
SPECIES = "Tectona grandis"


@pytest.fixture(scope="module")
def plot_points() -> np.ndarray:
    points, _labels, _trees = synthetic.generate_synthetic_plot(
        n_trees=3, plot_size_m=20.0, ground_z_variation=0.8,
        ground_point_density=20.0, leaves_per_tree=1500, seed=42,
    )
    return points


@pytest.fixture(scope="module")
def lone_tree() -> tuple[np.ndarray, float]:
    """One tapered stem with a crown, cropped out of its plot, and its true DBH.

    Tapered on purpose. A straight cylinder has the same diameter at every
    height, so it cannot tell a slice at 1.3 m from one at 1.7 m, which is how
    a wrong ground datum once passed every test written for it.
    """
    height, base_dbh, crown_depth = 14.0, 30.0, 6.0
    points, labels, _trees = synthetic.generate_synthetic_plot(
        plot_size_m=10.0, ground_point_density=1.0, leaves_per_tree=1500, seed=3,
        tree_overrides=[
            synthetic.TreeParams(
                x=5.0, y=5.0, z_ground=212.0, height=height, dbh_cm=base_dbh,
                crown_radius=2.5, crown_depth=crown_depth,
            )
        ],
    )
    stem_top = height - crown_depth * 0.4
    true_dbh = base_dbh * (1.0 - 0.5 * 1.3 / stem_top)
    return points[labels != synthetic.CLASS_GROUND], true_dbh


class TestPlotModeIsUntouched:
    def test_every_number_is_the_one_the_stages_produce(self, plot_points):
        """The plot path, re-run here stage by stage and compared with ==.

        Golden numbers would freeze qsm's answers as well, and this test is not
        about those. Chaining the stages by hand pins the orchestration - order,
        arguments, seeds, rounding - whatever the stages themselves return.
        """
        ground = ground_classification.classify_ground_array(plot_points)
        norm = height_normalization.normalize_height_array(plot_points, ground)
        chm, transform = canopy_height_model.compute_chm_array(
            norm, resolution=0.5, min_height=0.5
        )
        basins = tree_segmentation.watershed_segmentation(chm, min_height=3.0, min_distance=5)
        ids = tree_segmentation.assign_points_to_trees(norm, basins, transform, min_height=0.2)
        clouds = tree_segmentation.extract_tree_points(norm, ids)
        segmenter = wood_leaf_separation.WoodLeafSegmenter(model_path=None, backend="tlsep")

        expected = []
        for tid in sorted(clouds):
            tree = clouds[tid]
            wood = tree[segmenter.segment(tree) == wood_leaf_separation.WOOD]
            q = qsm.compute_qsm(wood, seed=tid)
            if q.dbh_cm <= 0 or q.height_m <= 0 or q.model_quality < qsm.MIN_DBH_FIT_QUALITY:
                continue
            carbon = allometric.calculate_carbon(
                dbh_cm=q.dbh_cm, height_m=q.height_m, species_sci=SPECIES,
                volume_m3=q.total_volume_m3,
            )
            expected.append({
                "tree_id": int(tid),
                "species_sci": SPECIES,
                "dbh_cm": round(q.dbh_cm, 2),
                "height_m": round(q.height_m, 2),
                "volume_m3": round(q.total_volume_m3, 4),
                "biomass_kg": round(carbon.biomass_kg, 2),
                "carbon_kg": round(carbon.carbon_kg, 2),
                "co2eq_kg": round(carbon.co2eq_kg, 2),
                "co2eq_low_kg": round(carbon.co2eq_low_kg, 2),
                "co2eq_high_kg": round(carbon.co2eq_high_kg, 2),
                "co2eq_volume_route_kg": round(carbon.co2eq_volume_route_kg, 2),
                "method_disagreement": round(carbon.method_disagreement, 4),
                "dbh_fit_quality": round(q.model_quality, 4),
                "point_count": len(tree),
                "location": {
                    "x": round(float(tree[:, 0].mean()), 3),
                    "y": round(float(tree[:, 1].mean()), 3),
                },
            })

        result = process_points(plot_points, default_species=SPECIES)

        assert expected, "the fixture measured nothing, so this would compare nothing"
        reported = [
            {key: getattr(tree, key) for key in expected[0]} for tree in result.trees
        ]
        assert reported == expected
        assert result.summary["detected_trees"] == len(clouds)
        assert result.summary["total_carbon_kg"] == round(
            sum(row["carbon_kg"] for row in expected), 2
        )

    def test_it_is_still_what_a_caller_gets_without_asking(self, plot_points):
        silent = process_points(plot_points)
        explicit = process_points(plot_points, input_mode="plot")

        assert silent == explicit
        assert silent.metadata["input_mode"] == "plot"
        assert silent.metadata["algorithms"]["tree_segmentation"] == "watershed"


class TestSingleTreeMode:
    def test_it_reports_what_the_single_tree_module_measured(self, lone_tree):
        points, _true_dbh = lone_tree
        direct = measure_single_tree(points, species_sci=SPECIES)
        assert direct.measured and direct.carbon is not None

        result = process_points(points, input_mode="single_tree", default_species=SPECIES)

        assert len(result.trees) == 1
        tree = result.trees[0]
        assert tree.dbh_cm == round(direct.dbh_cm, 2)
        assert tree.height_m == round(direct.height_m, 2)
        assert tree.volume_m3 == round(direct.total_volume_m3, 4)
        assert tree.dbh_fit_quality == round(direct.model_quality, 4)
        assert tree.species_sci == SPECIES
        assert tree.biomass_kg == round(direct.carbon.biomass_kg, 2)
        assert tree.carbon_kg == round(direct.carbon.carbon_kg, 2)
        assert tree.co2eq_kg == round(direct.carbon.co2eq_kg, 2)
        assert tree.co2eq_low_kg == round(direct.carbon.co2eq_low_kg, 2)
        assert tree.co2eq_high_kg == round(direct.carbon.co2eq_high_kg, 2)
        assert tree.uncertainty_basis == direct.carbon.uncertainty_basis
        assert tree.co2eq_volume_route_kg == round(direct.carbon.co2eq_volume_route_kg, 2)
        assert tree.point_count == len(points)
        assert result.summary["detected_trees"] == 1
        assert result.summary["measured_trees"] == 1
        assert result.summary["excluded_trees"] == 0
        assert result.summary["total_co2eq_kg"] == tree.co2eq_kg

    def test_it_finds_the_diameter_of_a_tapered_stem(self, lone_tree):
        points, true_dbh = lone_tree
        tree = process_points(points, input_mode="single_tree").trees[0]
        assert tree.dbh_cm == pytest.approx(true_dbh, rel=0.10)

    def test_both_modes_fill_the_same_shape(self, plot_points, lone_tree):
        """One contract. A reader must not need to know the mode to parse it."""
        plot = process_points(plot_points, default_species=SPECIES)
        single = process_points(lone_tree[0], input_mode="single_tree", default_species=SPECIES)

        assert single.metadata.keys() == plot.metadata.keys()
        assert single.summary.keys() == plot.summary.keys()
        assert single.metadata["algorithms"].keys() == plot.metadata["algorithms"].keys()
        filled = {k for k, v in vars(plot.trees[0]).items() if v is not None}
        assert {k for k, v in vars(single.trees[0]).items() if v is not None} == filled

    def test_the_metadata_does_not_claim_steps_that_did_not_run(self, lone_tree, monkeypatch):
        def must_not_run(*_args, **_kwargs):
            raise AssertionError("a plot stage ran on a single tree")

        monkeypatch.setattr(ground_classification, "classify_ground_array", must_not_run)
        monkeypatch.setattr(height_normalization, "normalize_height_array", must_not_run)
        monkeypatch.setattr(canopy_height_model, "compute_chm_array", must_not_run)
        monkeypatch.setattr(tree_segmentation, "watershed_segmentation", must_not_run)

        metadata = process_points(lone_tree[0], input_mode="single_tree").metadata

        assert metadata["input_mode"] == "single_tree"
        algorithms = metadata["algorithms"]
        assert algorithms["ground_segmentation"] == "not_run"
        assert algorithms["chm"] == "not_run"
        assert algorithms["tree_segmentation"] == "not_run"
        assert algorithms["height_normalization"] == "lowest_populated_bin_shift"
        # These three are the same code in both modes.
        assert algorithms["wood_leaf"] == "tlsep"
        assert algorithms["qsm"] == "ransac_dbh_maxz_height_taper_volume"
        assert algorithms["species"] == "stub"
        assert len(metadata["input_sha256"]) == 64
        assert metadata["n_input_points"] == len(lone_tree[0])

    def test_the_picture_is_the_labels_that_were_measured(
        self, lone_tree, tmp_path, monkeypatch
    ):
        points, _true_dbh = lone_tree
        labels: list[np.ndarray] = []
        original = wood_leaf_separation.WoodLeafSegmenter.segment

        def spy(self, pts):
            labels.append(np.asarray(original(self, pts)))
            return labels[-1]

        monkeypatch.setattr(wood_leaf_separation.WoodLeafSegmenter, "segment", spy)
        out = tmp_path / "tree.ply"
        process_points(points, input_mode="single_tree", segmented_ply_out=str(out))

        drawn, classes = read_segmented_ply(out)
        assert len(labels) == 1, "a second pass would draw labels nobody measured"
        assert np.array_equal(classes, labels[0])
        # Original heights, not the shifted ones: this is the user's own cloud.
        assert np.allclose(drawn, points, atol=1e-3)


class TestSingleTreeRefusals:
    def _only_exclusion(self, result):
        assert result.trees == []
        assert result.summary["detected_trees"] == 1
        assert result.summary["measured_trees"] == 0
        assert result.summary["excluded_trees"] == 1
        assert result.summary["total_co2eq_kg"] == 0
        (excluded,) = result.diagnostics.excluded_segments
        return excluded.stage, excluded.reason_code

    def test_no_wood_is_an_excluded_segment_and_is_still_drawn(
        self, lone_tree, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(
            wood_leaf_separation.WoodLeafSegmenter, "segment",
            lambda self, pts: np.full(len(pts), wood_leaf_separation.LEAF, dtype=np.uint8),
        )
        out = tmp_path / "tree.ply"
        result = process_points(
            lone_tree[0], input_mode="single_tree", segmented_ply_out=str(out)
        )
        assert self._only_exclusion(result) == ("wood_leaf", "WOOD_EMPTY")
        _drawn, classes = read_segmented_ply(out)
        assert set(classes.tolist()) == {wood_leaf_separation.LEAF}

    @pytest.mark.parametrize(
        ("dbh_cm", "quality", "reason"),
        [(0.0, 1.0, "QSM_INVALID"), (30.0, 0.1, "QSM_LOW_FIT_QUALITY")],
    )
    def test_an_unusable_stem_fit_is_an_excluded_segment(
        self, lone_tree, monkeypatch, dbh_cm, quality, reason
    ):
        monkeypatch.setattr(
            qsm, "compute_qsm",
            lambda wood, *, seed: SimpleNamespace(
                dbh_cm=dbh_cm, height_m=14.0, model_quality=quality
            ),
        )
        result = process_points(lone_tree[0], input_mode="single_tree")
        assert self._only_exclusion(result) == ("qsm", reason)

    def test_an_empty_cloud_is_refused_as_input(self):
        """EMPTY_CLOUD has no code in the result contract, and it should not get
        one: "1 detected, 1 excluded" would report a tree nobody scanned."""
        with pytest.raises(ValueError, match="no points"):
            process_points(np.empty((0, 3)), input_mode="single_tree")

    def test_an_unknown_mode_is_refused_before_any_work(self, lone_tree, monkeypatch):
        monkeypatch.setattr(
            ground_classification, "classify_ground_array",
            lambda *_a, **_k: pytest.fail("work started for a mode nobody defined"),
        )
        with pytest.raises(ValueError, match="input_mode"):
            process_points(lone_tree[0], input_mode="one_tree")


class TestCommandLine:
    def test_one_tree_through_the_real_cli(self, lone_tree, tmp_path):
        """A file, a process, a JSON result: the path the API takes."""
        points, true_dbh = lone_tree
        cloud = write_xyz_ply(points, tmp_path / "tree.ply")
        out, picture = tmp_path / "result.json", tmp_path / "picture.ply"

        completed = subprocess.run(
            [
                sys.executable, "-m", "pipeline.main", "process",
                "--input", str(cloud), "--output", str(out),
                "--input-mode", "single_tree", "--species", SPECIES,
                "--segmented-ply", str(picture),
            ],
            cwd=str(ML_ROOT), capture_output=True, text=True, timeout=300,
        )

        assert completed.returncode == 0, completed.stderr[-2000:]
        result = json.loads(out.read_text(encoding="utf-8"))
        assert result["metadata"]["input_mode"] == "single_tree"
        (tree,) = result["trees"]
        assert tree["dbh_cm"] == pytest.approx(true_dbh, rel=0.10)
        assert tree["species_sci"] == SPECIES
        assert tree["co2eq_kg"] > 0
        assert len(read_segmented_ply(picture)[0]) == len(points)

    def test_the_file_entry_point_passes_the_mode_on(self, lone_tree, tmp_path):
        cloud = write_xyz_ply(lone_tree[0], tmp_path / "tree.ply")
        assert process_point_cloud(cloud).metadata["input_mode"] == "plot"
        single = process_point_cloud(cloud, input_mode="single_tree")
        assert single.metadata["input_mode"] == "single_tree"
        assert single.summary["measured_trees"] == 1

    def test_an_unknown_mode_is_a_usage_error(self, lone_tree, tmp_path):
        cloud = write_xyz_ply(lone_tree[0], tmp_path / "tree.ply")
        out = tmp_path / "result.json"
        completed = CliRunner().invoke(
            cli,
            ["process", "--input", str(cloud), "--output", str(out), "--input-mode", "tree"],
        )
        assert completed.exit_code == 2
        assert "single_tree" in completed.output
        assert not out.exists()
