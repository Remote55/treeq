"""Cross-language transport fixtures, not scientific validation data."""

import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas.analyze import AnalyzeResponse

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = json.loads((ROOT / "contracts/fixtures/legacy-analysis-v1.json").read_text())


def fixture_payload(case):
    result = copy.deepcopy(FIXTURES["base"])
    for path, value in case.get("set", {}).items():
        parts = path.split(".")
        parent = result
        for key in parts[:-1]:
            parent = parent[int(key)] if isinstance(parent, list) else parent[key]
        parent[parts[-1]] = value
    for path in case.get("remove", []):
        parts = path.split(".")
        parent = result
        for key in parts[:-1]:
            parent = parent[int(key)] if isinstance(parent, list) else parent[key]
        del parent[parts[-1]]
    return result


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda case: case["name"])
def test_shared_legacy_transport_cases(case):
    payload = fixture_payload(case)
    if case["valid"]:
        AnalyzeResponse.model_validate(payload)
    else:
        with pytest.raises(ValidationError):
            AnalyzeResponse.model_validate(payload)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_estimates_are_not_serialized_as_null(value):
    payload = copy.deepcopy(FIXTURES["base"])
    payload["trees"][0]["carbon_kg"] = value
    with pytest.raises(ValidationError):
        AnalyzeResponse.model_validate(payload)


def test_unknown_measurement_and_sampling_evidence_stay_unknown():
    payload = fixture_payload(FIXTURES["cases"][1])
    result = AnalyzeResponse.model_validate(payload)
    assert result.trees[0].carbon_kg is None
    assert result.trees[0].point_count is None
    assert result.metadata.n_source_points is None


@pytest.mark.parametrize("collection", ["trees", "excluded"])
def test_duplicate_ids_are_rejected(collection):
    payload = copy.deepcopy(FIXTURES["base"])
    if collection == "trees":
        payload["trees"] *= 2
        payload["summary"].update(total_trees=2, measured_trees=2, detected_trees=3)
    else:
        payload["diagnostics"]["excluded_segments"] *= 2
        payload["summary"].update(excluded_trees=2, detected_trees=3)
    with pytest.raises(ValidationError):
        AnalyzeResponse.model_validate(payload)


def test_frozen_result_is_read_without_changing_its_bytes():
    path = ROOT / "apps/web/public/demo/result.json"
    raw = path.read_bytes()
    result = AnalyzeResponse.model_validate_json(raw)
    assert len(result.trees) == 3
    assert path.read_bytes() == raw


@pytest.mark.asyncio
async def test_invalid_producer_response_is_502_and_does_not_publish_artifact(
    client, monkeypatch, tmp_path,
):
    import app.api.v1.upload as upload
    from app.services.segmented_cloud_store import SegmentedCloudStore

    monkeypatch.setattr(upload.segmented_cloud_store, "store", SegmentedCloudStore(root=tmp_path))

    def invalid_pipeline(path, **kwargs):
        kwargs["segmented_ply_out"].write_bytes(b"test-only-artifact")
        result = copy.deepcopy(FIXTURES["base"])
        result["summary"]["total_trees"] = 99
        result["metadata"]["input_file"] = "private-operator-path"
        return result

    monkeypatch.setattr(upload, "run_pipeline", invalid_pipeline)
    response = await client.post(
        "/api/v1/upload/analyze",
        files={"file": ("tree.las", b"dummy-test-bytes", "application/octet-stream")},
    )
    assert response.status_code == 502
    assert response.json() == {"detail": "Analysis response was invalid."}
    assert "private-operator-path" not in response.text
    assert list(tmp_path.iterdir()) == []


def test_actual_optional_ml_fields_are_preserved():
    result = AnalyzeResponse.model_validate(fixture_payload(FIXTURES["cases"][4]))
    tree = result.model_dump()["trees"][0]
    assert tree["crown_radius_m"] == 3.5
    assert tree["species_confidence"] is None
    assert tree["wood_leaf_iou"] is None
