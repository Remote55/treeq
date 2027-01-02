"""Synthetic reporting-policy tests, not measurements or model validation."""

import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas.analyze import AnalyzeResponse
from app.schemas.legacy_assessment import LegacyAssessment
from app.services.legacy_assessment import build_legacy_assessment

FIXTURE = json.loads(
    (Path(__file__).resolve().parents[3] / "contracts/fixtures/legacy-assessment-v1.json")
    .read_text(encoding="utf-8")
)


def patch(value, assignments, removals=()):
    result = copy.deepcopy(value)
    for path, replacement in assignments.items():
        parts = path.split(".")
        cursor = result
        for part in parts[:-1]:
            cursor = cursor[int(part)] if isinstance(cursor, list) else cursor[part]
        key = int(parts[-1]) if isinstance(cursor, list) else parts[-1]
        cursor[key] = copy.deepcopy(replacement)
    for path in removals:
        parts = path.split(".")
        cursor = result
        for part in parts[:-1]:
            cursor = cursor[int(part)] if isinstance(cursor, list) else cursor[part]
        key = int(parts[-1]) if isinstance(cursor, list) else parts[-1]
        del cursor[key]
    return result


@pytest.mark.parametrize("case", FIXTURE["cases"], ids=lambda case: case["name"])
def test_shared_assessment_examples(case):
    payload = patch(FIXTURE["base_response"], case["set"], case.get("remove", []))
    expected = patch(FIXTURE["base_assessment"], case["expected_set"])
    response = AnalyzeResponse.model_validate(payload)
    before = response.model_dump()

    assessment = build_legacy_assessment(response)

    assert assessment.model_dump() == expected
    assert response.model_dump() == before, "The adapter must not rewrite historical evidence"
    assert assessment.completeness == "refused"
    assert assessment.primary_carbon_kg is None
    assert assessment.primary_co2eq_kg is None
    assert all(
        quantity.status != "accepted"
        for entity in assessment.entities
        for quantity in entity.quantities
    )


@pytest.mark.parametrize(
    "case", FIXTURE["invalid_assessments"], ids=lambda case: case["name"]
)
def test_shared_invalid_assessment_examples(case):
    invalid = patch(FIXTURE["base_assessment"], case["set"])
    with pytest.raises(ValidationError):
        LegacyAssessment.model_validate(invalid)


@pytest.mark.parametrize("bad_value", [float("inf"), float("-inf"), float("nan")])
def test_nonfinite_assessment_value_is_rejected(bad_value):
    payload = patch(FIXTURE["base_assessment"], {"entities.0.quantities.0.value": bad_value})
    with pytest.raises(ValidationError):
        LegacyAssessment.model_validate(payload)


def test_duplicate_reported_entities_are_rejected():
    payload = copy.deepcopy(FIXTURE["base_assessment"])
    payload["entities"].append(copy.deepcopy(payload["entities"][0]))
    with pytest.raises(ValidationError, match="Duplicate reported entity"):
        LegacyAssessment.model_validate(payload)


def test_duplicate_recorded_exclusions_are_rejected():
    payload = copy.deepcopy(FIXTURE["base_assessment"])
    payload["legacy_exclusions"].append(copy.deepcopy(payload["legacy_exclusions"][0]))
    with pytest.raises(ValidationError, match="Duplicate recorded exclusion"):
        LegacyAssessment.model_validate(payload)


def test_noncompleted_legacy_response_cannot_be_assessed_even_if_validation_was_bypassed():
    response = AnalyzeResponse.model_validate(FIXTURE["base_response"])
    response.metadata = response.metadata.model_copy(update={"status": "failed"})
    with pytest.raises(ValueError, match="completed legacy response"):
        build_legacy_assessment(response)


def test_adapter_does_not_invent_dependency_provenance():
    response = AnalyzeResponse.model_validate(
        patch(FIXTURE["base_response"], {"trees.0.dbh_cm": 0})
    )
    quantities = build_legacy_assessment(response).entities[0].quantities
    assert quantities[0].value is None
    assert quantities[0].status == "refused"
    assert quantities[2].value == 12
    assert quantities[2].status == "provisional"
    assert quantities[2].reason_codes == ["LEGACY_PROTOCOL_CONTEXT_UNRECORDED"]
    # This preserves a reported value, not permission to calculate new carbon
    # from unavailable geometry. A future RunReport needs recorded dependencies.


def test_assessment_scope_is_not_a_fabricated_user_request_or_new_run():
    assessment = build_legacy_assessment(AnalyzeResponse.model_validate(FIXTURE["base_response"]))
    payload = assessment.model_dump()
    assert payload["assessed_quantities"] == ["dbh", "height", "carbon_stock", "co2_stock_mass"]
    assert not {"requested_quantities", "run_id", "input_mode", "protocol", "datum"} & payload.keys()


def test_measured_rows_and_recorded_exclusions_are_separate():
    assessment = build_legacy_assessment(AnalyzeResponse.model_validate(FIXTURE["base_response"]))
    assert [entity.tree_id for entity in assessment.entities] == [1]
    assert [item.tree_id for item in assessment.legacy_exclusions] == [2]
    assert "quantities" not in assessment.legacy_exclusions[0].model_dump()


def test_attached_assessment_must_match_legacy_values():
    payload = copy.deepcopy(FIXTURE["base_response"])
    payload["assessment"] = copy.deepcopy(FIXTURE["base_assessment"])
    assert AnalyzeResponse.model_validate(payload).assessment is not None
    payload["assessment"]["entities"][0]["quantities"][0]["value"] = 99
    with pytest.raises(ValidationError, match="contradicts the legacy result"):
        AnalyzeResponse.model_validate(payload)


@pytest.mark.asyncio
async def test_api_derives_its_own_assessment_and_ignores_producer_claims(client, monkeypatch):
    import app.api.v1.upload as upload

    payload = copy.deepcopy(FIXTURE["base_response"])
    payload["assessment"] = {"completeness": "complete", "primary_carbon_kg": 9999}
    monkeypatch.setattr(upload, "run_pipeline", lambda path, **kwargs: payload)
    response = await client.post(
        "/api/v1/upload/analyze",
        files={"file": ("tree.las", b"dummy-test-bytes", "application/octet-stream")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["assessment"] == FIXTURE["base_assessment"]
    assert data["summary"] == AnalyzeResponse.model_validate(FIXTURE["base_response"]).summary.model_dump()
