"""Tiny CLI publication and provenance behavior, not empirical accuracy."""

import json

import pytest
from treeq_contracts import RunRequest

from tests.test_isolated_tree_protocol import request


def inputs(tmp_path):
    req = request(quantities=["observed_vertical_extent", "total_height"])
    req_path = tmp_path / "request.json"
    req_path.write_text(req.model_dump_json(), encoding="utf-8")
    cloud = tmp_path / "input.ply"
    cloud.write_bytes(
        b"ply\nformat ascii 1.0\nelement vertex 2\nproperty double x\n"
        b"property double y\nproperty double z\nend_header\n0 0 0\n0 0 4\n"
    )
    return req, req_path, cloud


def invoke(tmp_path, req_path, cloud):
    from pipeline.run_cli import main

    return main([
        "--request", str(req_path), "--input", str(cloud),
        "--output", str(tmp_path / "bundle.json"), "--run-id", "cli-test-1",
    ])


def test_real_cli_publishes_bound_report_snapshot_and_runtime_manifest(tmp_path):
    from treeq_contracts.bundle import parse_run_bundle

    req, req_path, cloud = inputs(tmp_path)
    assert invoke(tmp_path, req_path, cloud) == 0
    payload = json.loads((tmp_path / "bundle.json").read_text())
    bundle = parse_run_bundle(payload, request=req, run_id="cli-test-1")
    by_name = {q.name: q for q in bundle.report.quantities}
    assert by_name["observed_vertical_extent"].value == 4
    assert by_name["observed_vertical_extent"].status == "provisional"
    assert by_name["total_height"].value is None
    assert bundle.report.execution == "completed" and bundle.report.completeness == "refused"
    assert bundle.runtime_manifest["source"]["files"]
    assert bundle.runtime_manifest["environment"]["packages"]["numpy"]
    assert not list(tmp_path.glob("*.tmp"))


def test_cli_does_not_overwrite_original_output(tmp_path):
    _, req_path, cloud = inputs(tmp_path)
    original = b"original report must survive"
    (tmp_path / "bundle.json").write_bytes(original)
    assert invoke(tmp_path, req_path, cloud) != 0
    assert (tmp_path / "bundle.json").read_bytes() == original


def test_malformed_input_never_publishes_report_or_server_path(tmp_path, capsys):
    _, req_path, cloud = inputs(tmp_path)
    cloud.write_bytes(b"not a point cloud")
    assert invoke(tmp_path, req_path, cloud) == 2
    assert not (tmp_path / "bundle.json").exists()
    captured = capsys.readouterr()
    assert str(tmp_path) not in captured.err


def test_invalid_request_does_not_publish_output(tmp_path):
    _, req_path, cloud = inputs(tmp_path)
    req_path.write_text('{"units":"guess"}')
    assert invoke(tmp_path, req_path, cloud) == 2
    assert not (tmp_path / "bundle.json").exists()


def test_failed_atomic_write_leaves_no_partial_output_or_temp_file(tmp_path, monkeypatch):
    from pipeline import run_cli

    _, req_path, cloud = inputs(tmp_path)

    def broken_fsync(_fd):
        raise OSError("Synthetic disk failure")

    monkeypatch.setattr(run_cli.os, "fsync", broken_fsync)
    assert invoke(tmp_path, req_path, cloud) != 0
    assert not (tmp_path / "bundle.json").exists()
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("change", ["snapshot", "runtime_manifest", "run_id", "request"])
def test_bundle_rejects_tampered_or_swapped_identity(tmp_path, change):
    from treeq_contracts.bundle import parse_run_bundle

    req, req_path, cloud = inputs(tmp_path)
    assert invoke(tmp_path, req_path, cloud) == 0
    payload = json.loads((tmp_path / "bundle.json").read_text())
    expected_request = req
    if change == "snapshot":
        payload["snapshot"]["datum"]["datum_m"] += 1
    elif change == "runtime_manifest":
        payload["runtime_manifest"]["environment"]["packages"]["numpy"] = "forged-version"
    elif change == "run_id":
        payload["report"]["run_id"] = "different-run"
    else:
        expected_request = RunRequest.model_validate(dict(req.model_dump(), request_id="different"))
    with pytest.raises(ValueError):
        parse_run_bundle(payload, request=expected_request, run_id="cli-test-1")
