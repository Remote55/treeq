"""Behavioral parity and canonical identity checks for the new boundary."""

import importlib.util
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
CASES = json.loads((ROOT / "contracts/fixtures/run-v2-cases.json").read_text())["cases"]


@pytest.fixture
def sample_report():
    from scripts.tests.run_fixture_data import report

    return report()


def test_package_is_importable_without_api_or_ml_path_hacks():
    assert importlib.util.find_spec("treeq_contracts") is not None, (
        "Installable shared contract is missing"
    )


def test_shared_fixture_corpus_matches_its_source():
    from scripts.tests.run_fixture_data import corpus

    assert json.loads((ROOT / "contracts/fixtures/run-v2-cases.json").read_text()) == corpus()


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_shared_contract_case(case):
    from treeq_contracts import RunReport, RunRequest

    model = RunRequest if case["kind"] == "request" else RunReport
    if case["valid"]:
        parsed = model.model_validate(case["payload"])
        assert model.model_validate_json(parsed.model_dump_json()) == parsed
    else:
        with pytest.raises(ValidationError):
            model.model_validate(case["payload"])


@pytest.mark.parametrize(
    "value", [float("nan"), float("inf"), -float("inf"), True, "30"]
)
def test_no_non_json_quantities(value, sample_report):
    from treeq_contracts import RunReport

    payload = sample_report
    payload["quantities"][0]["value"] = value
    with pytest.raises(ValidationError):
        RunReport.model_validate(payload)


def test_digest_has_published_bytes_and_normalizes_numeric_spelling():
    from treeq_contracts import canonical_bytes, digest

    assert (
        canonical_bytes({"z": -0.0, "a": 1})
        == b'["object",[["a",["number","3ff0000000000000"]],["z",["number","0000000000000000"]]]]'
    )
    assert digest({"a": 1, "z": -0.0}) == digest({"z": 0, "a": 1.0})
    assert digest({"a": "1"}) != digest({"a": 1})


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), 9007199254740992, "\ud800", {"non_ascii_\u03c1": 1}],
)
def test_digest_rejects_nonportable_values(value):
    from treeq_contracts import canonical_bytes

    with pytest.raises(ValueError):
        canonical_bytes(value)


def test_exaggerated_python_integer_is_a_validation_error_not_a_runtime_crash(sample_report):
    from treeq_contracts import RunReport, canonical_bytes

    with pytest.raises(ValueError):
        canonical_bytes(10**400)
    payload = sample_report
    payload["input_lineage"]["source_points"] = 10**400
    with pytest.raises(ValidationError):
        RunReport.model_validate(payload)


def test_bound_parser_rejects_other_request_or_other_original_file(sample_report):
    from treeq_contracts import RunRequest, parse_run_report

    payload = sample_report
    req = RunRequest.model_validate(payload["request"])
    assert (
        parse_run_report(payload, request=req, original_file_sha256="d" * 64).run_id
        == "run-fixture-1"
    )
    with pytest.raises(ValueError):
        parse_run_report(payload, request=req, original_file_sha256="f" * 64)
    other = req.model_copy(update={"request_id": "other-request"})
    with pytest.raises(ValueError):
        parse_run_report(payload, request=other, original_file_sha256="d" * 64)


def test_modified_model_instance_is_revalidated_before_publication(sample_report):
    from treeq_contracts import RunReport, parse_run_report

    parsed = RunReport.model_validate(sample_report)
    parsed.quantities[0].value = True
    with pytest.raises(ValidationError):
        parse_run_report(parsed, request=parsed.request, original_file_sha256="d" * 64)
