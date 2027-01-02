"""Synthetic contract cases only; none are measurements or benchmark evidence."""

import json
import struct
from copy import deepcopy
from hashlib import sha256
from pathlib import Path


def reference_digest(value):
    # Test-only independent encoder for the published tagged-F64 specification.
    def tag(item):
        if item is None:
            return ["null"]
        if isinstance(item, bool):
            return ["boolean", item]
        if isinstance(item, (float, int)):
            return ["number", struct.pack(">d", float(item) if item else 0.0).hex()]
        if isinstance(item, str):
            return ["string", item]
        if isinstance(item, list):
            return ["array", [tag(child) for child in item]]
        return ["object", [[key, tag(item[key])] for key in sorted(item)]]

    preimage = json.dumps(tag(value), ensure_ascii=False, separators=(",", ":"))
    return sha256(preimage.encode("utf-8")).hexdigest()


def request():
    return {
        "schema_version": "treeq.run-request.v2",
        "protocol_version": "treeq.isolated-tree.v1",
        "request_id": "request-fixture-1",
        "input": {
            "mode": "isolated_tree",
            "format": "ply",
            "units": "m",
            "axes": "xyz_z_up",
            "isolated_tree_declared": True,
            "acquisition": "tls",
            "leaf_state": "unknown",
            "datum": {
                "strategy": "explicit",
                "source_z": 0.0,
                "source_reference": "Synthetic fixture datum",
                "estimator": None,
            },
        },
        "requested_quantities": ["dbh", "total_height"],
    }


def quantity(name, value, status, reasons=None, dependencies=None):
    definitions = {
        "dbh": ("cm", "none"),
        "total_height": ("m", "none"),
        "observed_vertical_extent": ("m", "none"),
        "wood_density": ("kg/m3", "none"),
        "agb": ("kg", "aboveground_biomass"),
        "bgb": ("kg", "belowground_biomass"),
        "aboveground_carbon": ("kg C", "aboveground_carbon"),
        "total_biomass_carbon": ("kg C", "total_biomass_carbon"),
        "co2eq_stock": ("kg CO2e", "aboveground_carbon"),
    }
    unit, pool = definitions[name]
    return {
        "quantity_id": name,
        "name": name,
        "unit": unit,
        "pool": pool,
        "value": value,
        "status": status,
        "reasons": reasons or [],
        "dependencies": dependencies or [],
        "method": {"method_id": "synthetic-contract-only", "version": "1"},
        "source_refs": ["fixture:software-only"],
        "assumptions": [],
        "diagnostics": [],
    }


def reason(code="QC_REFUSED", upstream_ids=None):
    return {"code": code, "upstream_ids": upstream_ids or []}


def report():
    req = request()
    transform = {
        "version": "treeq.transform.v1",
        "source_units": "m",
        "axes": "xyz_z_up",
        "target_units": "m",
    }
    return {
        "schema_version": "treeq.run-report.v2",
        "original_file_sha256": "d" * 64,
        "run_id": "run-fixture-1",
        "parent_run_id": None,
        "request": req,
        "request_digest": reference_digest(req),
        "protocol_digest": "a" * 64,
        "runtime": {
            "code_revision": "b" * 40,
            "code_reason": None,
            "code_dirty": False,
            "dirty_reason": None,
            "source_digest": None,
            "source_reason": "REVISION_REFERENCED",
            "environment_digest": "c" * 64,
            "environment_reason": None,
            "platform": "synthetic-fixture",
        },
        "registries": [],
        "started_at_unix_ms": 1000,
        "finished_at_unix_ms": 1001,
        "execution": "completed",
        "execution_reason": None,
        "completeness": "partial",
        "input_lineage": {
            "original_file_sha256": "d" * 64,
            "source_points": 4,
            "parsed_points": 4,
            "rejected_points": 0,
            "analysed_points": 4,
            "normalized_xyz_sha256": "e" * 64,
            "analysed_xyz_sha256": "e" * 64,
            "transform": transform,
            "transform_digest": reference_digest(transform),
            "sampling": {"method": "all", "seed": None, "source_indices_sha256": None},
            "effective_limits": {"max_source_points": 10, "max_analysed_points": 10},
        },
        "input_reason": None,
        "quantities": [
            quantity("dbh", 30.0, "accepted"),
            quantity("total_height", None, "refused", [reason("TOP_UNOBSERVED")]),
        ],
        "aggregates": [],
        "limitations": ["SYNTHETIC_CONTRACT_ONLY"],
    }


def corpus():
    cases = []

    def add(case_id, kind, valid, payload):
        cases.append(
            {"id": case_id, "kind": kind, "valid": valid, "payload": deepcopy(payload)}
        )

    req = request()
    add("valid_request", "request", True, req)
    unicode_request = request()
    unicode_request["input"]["datum"]["source_reference"] = chr(0x1F332) * 300
    add("unicode_reference_code_points", "request", True, unicode_request)
    unicode_request["input"]["datum"]["source_reference"] = chr(0x1F332) * 501
    add("unicode_reference_too_long", "request", False, unicode_request)
    estimated = request()
    estimated["input"]["datum"] = {
        "strategy": "estimate",
        "source_z": None,
        "source_reference": None,
        "estimator": "lowest-populated-bin.v1",
    }
    add("explicit_estimation_opt_in", "request", True, estimated)
    for name, mutate in [
        ("unknown_key", lambda x: x.update(fake_verified=True)),
        ("unknown_version", lambda x: x.update(schema_version="treeq.run-request.v99")),
        ("empty_request", lambda x: x.update(requested_quantities=[])),
        ("duplicate_request", lambda x: x.update(requested_quantities=["dbh", "dbh"])),
        ("unknown_units", lambda x: x["input"].update(units="unknown")),
        ("unsupported_axes", lambda x: x["input"].update(axes="yxz")),
        (
            "not_declared_isolated",
            lambda x: x["input"].update(isolated_tree_declared=False),
        ),
        ("datum_boolean", lambda x: x["input"]["datum"].update(source_z=True)),
        ("datum_string", lambda x: x["input"]["datum"].update(source_z="0")),
        (
            "explicit_without_source",
            lambda x: x["input"]["datum"].update(source_reference=None),
        ),
        (
            "estimate_without_opt_in",
            lambda x: x["input"]["datum"].update(strategy="estimate"),
        ),
    ]:
        bad = request()
        mutate(bad)
        add(name, "request", False, bad)
    good = report()
    add("valid_partial_report", "report", True, good)
    signed = report()
    signed["quantities"][0]["diagnostics"] = [
        {"name": "datum_z_m", "value": -2, "unit": "m", "missing_reason": None}
    ]
    add("signed_datum_diagnostic", "report", True, signed)
    complete = report()
    complete["quantities"][1] = quantity("total_height", 18.0, "accepted")
    complete["completeness"] = "complete"
    add("valid_complete_report", "report", True, complete)
    for status, base in [("accepted", complete), ("refused", good)]:
        unrelated = deepcopy(base)
        unrelated["request"]["requested_quantities"] = ["dbh"]
        unrelated["request_digest"] = reference_digest(unrelated["request"])
        unrelated["completeness"] = "complete"
        add("unrequested_" + status + "_quantity_completed", "report", False, unrelated)
    provisional = deepcopy(complete)
    for q in provisional["quantities"]:
        q.update(status="provisional", reasons=[reason("DECLARED_CONTEXT_ONLY")])
    provisional["completeness"] = "refused"
    add("provisional_only_refused", "report", True, provisional)
    zero = deepcopy(complete)
    zero["request"]["requested_quantities"] = ["observed_vertical_extent"]
    zero["request_digest"] = reference_digest(zero["request"])
    zero["quantities"] = [quantity("observed_vertical_extent", 0.0, "accepted")]
    add("real_zero_extent", "report", True, zero)
    failed = report()
    failed.update(
        execution="failed",
        execution_reason="INPUT_MALFORMED",
        completeness=None,
        input_lineage=None,
        input_reason="NOT_PARSED",
        quantities=[],
    )
    add("valid_execution_failure", "report", True, failed)
    for execution in ["failed", "interrupted"]:
        unrelated = deepcopy(failed)
        unrelated["execution"] = execution
        unrelated["execution_reason"] = "RUN_" + execution.upper()
        unrelated["request"]["requested_quantities"] = ["dbh"]
        unrelated["request_digest"] = reference_digest(unrelated["request"])
        unrelated["quantities"] = [
            quantity("dbh", None, "refused", [reason()]),
            quantity("total_height", None, "refused", [reason()]),
        ]
        add("unrequested_refused_quantity_" + execution, "report", False, unrelated)
    dirty = report()
    dirty["runtime"].update(code_dirty=True, source_digest="a" * 64, source_reason=None)
    add("dirty_code_with_source_identity", "report", True, dirty)
    dirty["runtime"].update(source_digest=None, source_reason="SOURCE_NOT_CAPTURED")
    add("dirty_code_without_source_identity", "report", False, dirty)
    for name, mutate in [
        ("forged_request_digest", lambda x: x.update(request_digest="f" * 64)),
        (
            "duplicate_quantity_id",
            lambda x: x["quantities"][1].update(quantity_id="dbh"),
        ),
        (
            "missing_dependency",
            lambda x: x["quantities"][0].update(dependencies=["absent"]),
        ),
        (
            "dependency_cycle",
            lambda x: (
                x["quantities"][0].update(dependencies=["total_height"]),
                x["quantities"][1].update(dependencies=["dbh"]),
            ),
        ),
        ("refused_has_value", lambda x: x["quantities"][1].update(value=18)),
        ("accepted_null", lambda x: x["quantities"][0].update(value=None)),
        ("wrong_unit", lambda x: x["quantities"][0].update(unit="m")),
        ("fake_completeness", lambda x: x.update(completeness="complete")),
        (
            "failed_complete",
            lambda x: x.update(execution="failed", execution_reason="FAILED"),
        ),
        (
            "missing_requested_result",
            lambda x: x.update(quantities=x["quantities"][:1]),
        ),
        (
            "forged_transform",
            lambda x: x["input_lineage"]["transform"].update(source_units="cm"),
        ),
        (
            "forged_transform_digest",
            lambda x: x["input_lineage"].update(transform_digest="f" * 64),
        ),
        ("invalid_counts", lambda x: x["input_lineage"].update(parsed_points=5)),
        ("count_boolean", lambda x: x["input_lineage"].update(analysed_points=True)),
        ("count_string", lambda x: x["input_lineage"].update(analysed_points="4")),
        (
            "unsafe_integer",
            lambda x: x["input_lineage"]["effective_limits"].update(
                max_source_points=9007199254740992
            ),
        ),
        (
            "all_sampling_changed_hash",
            lambda x: x["input_lineage"].update(analysed_xyz_sha256="f" * 64),
        ),
        (
            "exceeded_effective_budget",
            lambda x: x["input_lineage"]["effective_limits"].update(
                max_analysed_points=3
            ),
        ),
        (
            "accepted_unknown_runtime",
            lambda x: x["runtime"].update(
                code_revision=None, code_reason="UNKNOWN_REVISION"
            ),
        ),
        (
            "accepted_unknown_dirty",
            lambda x: x["runtime"].update(
                code_dirty=None, dirty_reason="DIRTY_UNKNOWN"
            ),
        ),
        ("hash_trailing_newline", lambda x: x.update(protocol_digest="a" * 64 + "\n")),
    ]:
        bad = report()
        mutate(bad)
        add(name, "report", False, bad)
    bad = deepcopy(provisional)
    bad["completeness"] = "complete"
    add("provisional_only_complete", "report", False, bad)
    agb = deepcopy(complete)
    agb["request"]["requested_quantities"] = ["agb"]
    agb["request_digest"] = reference_digest(agb["request"])
    agb["registries"] = [
        {"registry_id": "fixture-only", "digest": "f" * 64, "missing_reason": None}
    ]
    agb["quantities"].extend(
        [
            quantity("wood_density", 570, "accepted"),
            quantity(
                "agb",
                100,
                "accepted",
                dependencies=["dbh", "total_height", "wood_density"],
            ),
        ]
    )
    agb["aggregates"] = [
        {
            "aggregate_id": "agb-total",
            "member_ids": ["agb"],
            "value": 100,
            "unit": "kg",
            "pool": "aboveground_biomass",
            "method": {"method_id": "synthetic-contract-only", "version": "1"},
        }
    ]
    add("compatible_accepted_aggregate", "report", True, agb)
    recursive = deepcopy(agb)
    recursive["request"]["requested_quantities"] = ["co2eq_stock"]
    recursive["request_digest"] = reference_digest(recursive["request"])
    recursive["aggregates"] = []
    recursive["quantities"].extend(
        [
            quantity("aboveground_carbon", 47, "accepted", dependencies=["agb"]),
            quantity("co2eq_stock", 172, "accepted", dependencies=["aboveground_carbon"]),
        ]
    )
    for q in recursive["quantities"]:
        q["quantity_id"] = "intermediate-" + q["name"]
        q["dependencies"] = ["intermediate-" + dep for dep in q["dependencies"]]
    add("valid_recursive_dependency_closure", "report", True, recursive)
    for execution in ["failed", "interrupted"]:
        stopped = deepcopy(recursive)
        stopped.update(
            execution=execution,
            execution_reason="RUN_" + execution.upper(),
            completeness=None,
        )
        for q in stopped["quantities"]:
            q.update(
                status="refused",
                value=None,
                reasons=[
                    reason("DEPENDENCY_UNAVAILABLE", q["dependencies"])
                    if q["dependencies"] else reason()
                ],
            )
        add("valid_" + execution + "_recursive_dependency_closure", "report", True, stopped)
    missing_registry = deepcopy(agb)
    missing_registry["registries"] = []
    add("accepted_agb_missing_registry", "report", False, missing_registry)
    for status in ["refused", "unsupported", "provisional"]:
        bad = deepcopy(agb)
        bad["quantities"][0].update(
            status=status,
            value=30 if status == "provisional" else None,
            reasons=[reason("UPSTREAM_LIMIT")],
        )
        add("derived_promotes_" + status, "report", False, bad)
        valid = deepcopy(bad)
        valid["quantities"][-1].update(
            value=100 if status == "provisional" else None,
            status="provisional" if status == "provisional" else "refused",
            reasons=[
                reason(
                    "DEPENDENCY_PROVISIONAL"
                    if status == "provisional"
                    else "DEPENDENCY_UNAVAILABLE",
                    ["dbh"],
                )
            ],
        )
        valid.update(completeness="refused", aggregates=[])
        add("propagated_" + status, "report", True, valid)
    mixed = deepcopy(agb)
    mixed["request"]["requested_quantities"] = ["agb", "bgb"]
    mixed["request_digest"] = reference_digest(mixed["request"])
    mixed["quantities"].append(quantity("bgb", 24, "accepted", dependencies=["agb"]))
    mixed["aggregates"][0].update(member_ids=["agb", "bgb"], value=124)
    add("mixed_pool_aggregate", "report", False, mixed)
    invalid_total = deepcopy(agb)
    invalid_total["aggregates"][0]["value"] = 101
    add("incorrect_aggregate_sum", "report", False, invalid_total)
    return {
        "purpose": "Synthetic software fixtures; no empirical accuracy claims",
        "cases": cases,
    }


if __name__ == "__main__":
    target = (
        Path(__file__).resolve().parents[2] / "contracts/fixtures/run-v2-cases.json"
    )
    target.write_text(
        json.dumps(corpus(), indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )
