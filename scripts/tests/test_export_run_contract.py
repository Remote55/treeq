"""Generated v2 artifacts must bind to the installed canonical package."""

from scripts.export_analysis_contract import ROOT, generate_zod


def test_generator_can_name_new_contract_without_rebranding_legacy_output():
    result = generate_zod(
        "treeq.run-request.v2",
        {"type": "string"},
        root_name="RunRequest",
        constant_name="RUN_REQUEST_VERSION",
    )
    assert "export const RunRequestSchema = z.string()" in result
    assert 'RUN_REQUEST_VERSION = "treeq.run-request.v2"' in result
    assert "AnalyzeResponseSchema" not in result


def test_v2_generated_contracts_have_no_drift():
    from scripts.export_run_contract import artifacts

    for path, content in artifacts().items():
        assert (ROOT / path).read_text(encoding="utf-8") == content, str(path)
