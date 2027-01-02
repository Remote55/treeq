"""Export the legacy API model to JSON Schema and a small generated Zod module.

This deliberately supports only the schema vocabulary used by this contract.
New unsupported keywords stop generation instead of silently weakening checks.
Cross-field validators are explicit in Python/TS, with shared fixture tests.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = Path("contracts/schema/legacy-analysis-v1.schema.json")
WEB_PATH = Path("apps/web/src/lib/generated/legacy-analysis-v1.ts")
ANNOTATIONS = {"title", "description", "default", "$defs", "$id", "$schema"}
KEYWORDS = ANNOTATIONS | {
    "$ref",
    "type",
    "anyOf",
    "enum",
    "const",
    "properties",
    "required",
    "additionalProperties",
    "items",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minLength",
    "maxLength",
    "pattern",
    "minItems",
    "maxItems",
}


def canonical_schema() -> tuple[str, dict[str, Any]]:
    path = ROOT / "services/api/app/schemas/analyze.py"
    spec = importlib.util.spec_from_file_location("treeq_legacy_analysis_export", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load canonical analysis schema")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    # Build-tool import context only; production imports remain normal app.*.
    # This also lets the exporter run in a Pydantic-only environment in CI.
    api_source = str(ROOT / "services/api")
    sys.path.insert(0, api_source)
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(api_source)
    return module.LEGACY_CONTRACT_VERSION, module.AnalyzeResponse.model_json_schema()


def generate_zod(
    version: str,
    schema: dict[str, Any],
    *,
    root_name: str = "AnalyzeResponse",
    constant_name: str = "LEGACY_CONTRACT_VERSION",
) -> str:
    definitions = schema.get("$defs", {})
    emitted: dict[str, str] = {}
    visiting: set[str] = set()

    def define(name: str) -> None:
        if name in emitted:
            return
        if name in visiting:
            raise ValueError("Recursive schemas need an explicit generator extension")
        visiting.add(name)
        expression = render(definitions[name])
        emitted[name] = expression
        visiting.remove(name)

    def render(node: dict[str, Any]) -> str:
        unknown = node.keys() - KEYWORDS
        if unknown:
            raise ValueError(f"Unsupported JSON Schema keywords: {sorted(unknown)}")
        if "$ref" in node:
            if node.keys() - ANNOTATIONS - {"$ref"}:
                raise ValueError("Reference siblings require explicit support")
            prefix = "#/$defs/"
            if not node["$ref"].startswith(prefix):
                raise ValueError("External schema references are unsupported")
            name = node["$ref"][len(prefix) :]
            define(name)
            return f"{name}Schema"
        if "anyOf" in node:
            if node.keys() - ANNOTATIONS - {"anyOf"}:
                raise ValueError("Union siblings require explicit support")
            return (
                "z.union([" + ", ".join(render(item) for item in node["anyOf"]) + "])"
            )
        if "enum" in node:
            if node.get("type") != "string" or node.keys() - ANNOTATIONS - {
                "enum",
                "type",
            }:
                raise ValueError("Only plain string enums are supported")
            return f"z.enum({json.dumps(node['enum'])})"
        if "const" in node:
            if node.get("type") != "string" or node.keys() - ANNOTATIONS - {
                "const",
                "type",
            }:
                raise ValueError("Only plain string literals are supported")
            return f"z.literal({json.dumps(node['const'])})"
        kind = node.get("type")
        vocabulary = {
            "object": {"properties", "required", "additionalProperties"},
            "array": {"items", "minItems", "maxItems"},
            "number": {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"},
            "integer": {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"},
            "string": {"minLength", "maxLength", "pattern"},
            "boolean": set(),
            "null": set(),
        }
        if node.keys() - ANNOTATIONS - {"type"} - vocabulary.get(kind, set()):
            raise ValueError(f"Unsupported keyword for schema type: {kind}")
        if kind == "object":
            extra = node.get("additionalProperties")
            required = set(node.get("required", []))
            if required - node.get("properties", {}).keys():
                raise ValueError(
                    "Required keys without declared properties are unsupported"
                )
            if isinstance(extra, dict):
                if node.get("properties"):
                    raise ValueError(
                        "Mixed record/object schemas require explicit support"
                    )
                return f"z.record({render(extra)})"
            fields = []
            for key, value in node.get("properties", {}).items():
                field = render(value)
                if key not in required:
                    field += ".optional()"
                fields.append(f"  {json.dumps(key)}: {field},")
            policy = (
                "strict"
                if extra is False
                else "passthrough"
                if extra is True
                else "strip"
            )
            return "z.object({\n" + "\n".join(fields) + f"\n}}).{policy}()"
        if kind == "array":
            result = f"z.array({render(node['items'])})"
        elif kind in {"number", "integer"}:
            result = "z.number().finite()" + (
                ".int().safe()" if kind == "integer" else ""
            )
        elif kind in {"string", "boolean", "null"}:
            result = f"z.{kind}()"
        else:
            raise ValueError(f"Unsupported schema type: {kind}")
        constraints = {
            "minimum": "min",
            "maximum": "max",
            "exclusiveMinimum": "gt",
            "exclusiveMaximum": "lt",
            "minLength": "min",
            "maxLength": "max",
            "minItems": "min",
            "maxItems": "max",
        }
        string_lengths = []
        for key, method in constraints.items():
            if key in node:
                if kind == "string" and key in {"minLength", "maxLength"}:
                    operator = ">=" if key == "minLength" else "<="
                    string_lengths.append(
                        f".refine((value) => [...value].length {operator} {node[key]})"
                    )
                else:
                    result += f".{method}({json.dumps(node[key])})"
        if "pattern" in node:
            result += f".regex(new RegExp({json.dumps(node['pattern'])}))"
        return result + "".join(string_lengths)

    root = render(schema)
    emitted[root_name] = root
    lines = [
        "// Generated by scripts/export_analysis_contract.py. Do not edit.",
        "// Structural checks only; analysis-contract.ts applies semantic rules.",
        "import { z } from 'zod';",
        "",
        f"export const {constant_name} = {json.dumps(version)} as const;",
        "",
    ]
    for name, expression in emitted.items():
        lines.extend(
            [
                f"export const {name}Schema = {expression};",
                f"export type {name} = z.infer<typeof {name}Schema>;",
                "",
            ]
        )
    return "\n".join(lines)


def artifacts() -> dict[Path, str]:
    version, schema = canonical_schema()
    return {
        SCHEMA_PATH: json.dumps(schema, ensure_ascii=True, indent=2, sort_keys=True)
        + "\n",
        WEB_PATH: generate_zod(version, schema),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    stale = []
    for relative, content in artifacts().items():
        path = ROOT / relative
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(relative.as_posix())
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
    print(json.dumps({"status": "stale" if stale else "ok", "stale": stale}))
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
