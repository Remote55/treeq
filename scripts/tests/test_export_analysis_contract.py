"""Guard the supported schema subset and checked-in generated boundaries."""

import pytest
from scripts.export_analysis_contract import ROOT, artifacts, generate_zod


@pytest.mark.parametrize("schema", [
    {"type": "object", "required": ["missing"]},
    {"type": "object", "required": ["x"], "additionalProperties": {"type": "string"}},
    {"type": "number", "multipleOf": 2},
    {"type": "object", "minimum": 1},
    {"type": "integer", "const": 2},
    {"$ref": "https://example.invalid/schema"},
    {"type": "string", "format": "date-time"},
    {"anyOf": [{"type": "string"}, {"type": "null"}], "minLength": 3},
])
def test_unsupported_constraints_fail_generation(schema):
    with pytest.raises(ValueError):
        generate_zod("test", schema)


def test_generated_contracts_match_the_canonical_model():
    for path, content in artifacts().items():
        assert (ROOT / path).read_text(encoding="utf-8") == content, str(path)
