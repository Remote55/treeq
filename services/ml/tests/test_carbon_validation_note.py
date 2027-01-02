"""Scope wording follows committed evidence; no cohort rerun or accuracy test."""

import json
from pathlib import Path

import pytest

from pipeline.allometric import CARBON_VALIDATION_NOTE, calculate_carbon


def test_note_acknowledges_the_archived_harvested_agb_comparison():
    artifact = Path(__file__).resolve().parents[3] / "docs/evidence/cameroon_61/result.json"
    evidence = json.loads(artifact.read_text(encoding="utf-8"))
    assert evidence["metrics"]["cohort_size"] > 0
    assert "chave_route_b_ape_pct_median" in evidence["metrics"]
    assert "tver_route_b_ape_pct_median" in evidence["metrics"]
    assert "Cameroon harvested AGB comparison" in CARBON_VALIDATION_NOTE
    assert "isolated, leaf-stripped trees" in CARBON_VALIDATION_NOTE


def test_note_preserves_scope_and_does_not_publish_the_old_density_error():
    assert CARBON_VALIDATION_NOTE.isascii()
    assert "does not validate" in CARBON_VALIDATION_NOTE
    for limitation in (
        "full plot pipeline",
        "wood/leaf segmentation",
        "Thailand",
        "belowground biomass (BGB)",
        "carbon fraction",
        "density or method sensitivity",
        "not a 95% confidence interval",
    ):
        assert limitation in CARBON_VALIDATION_NOTE
    assert "41%" not in CARBON_VALIDATION_NOTE
    assert "600" not in CARBON_VALIDATION_NOTE


@pytest.mark.parametrize("species", [None, "Tectona grandis", "Unknown sp."])
def test_chave_result_carries_the_current_scope_note(species):
    result = calculate_carbon(dbh_cm=30, height_m=18, species_sci=species)
    assert result.method == "chave_pantropical"
    assert CARBON_VALIDATION_NOTE in result.uncertainty_basis
