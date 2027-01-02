"""Identity, lineage and status propagation; not scientific QC selection."""

import math
from typing import TYPE_CHECKING

from .canonical import canonical_bytes, digest

if TYPE_CHECKING:
    from .report import RunReport

UNITS_POOLS = {
    "dbh": ("cm", "none"),
    "total_height": ("m", "none"),
    "observed_vertical_extent": ("m", "none"),
    "wood_density": ("kg/m3", "none"),
    "agb": ("kg", "aboveground_biomass"),
    "bgb": ("kg", "belowground_biomass"),
    "aboveground_carbon": ("kg C", "aboveground_carbon"),
    "total_biomass_carbon": ("kg C", "total_biomass_carbon"),
}
DEPENDENCIES = {
    "agb": {"dbh", "total_height", "wood_density"},
    "bgb": {"agb"},
    "aboveground_carbon": {"agb"},
    "total_biomass_carbon": {"agb", "bgb"},
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def validate_report(report: "RunReport") -> None:
    canonical_bytes(report.model_dump(mode="json"))
    require(
        report.request_digest == digest(report.request.model_dump(mode="json")),
        "Request digest mismatch",
    )
    require(report.parent_run_id != report.run_id, "Run cannot be its own parent")
    require(
        report.finished_at_unix_ms >= report.started_at_unix_ms,
        "Invalid execution time order",
    )
    require(
        (report.execution == "completed") == (report.execution_reason is None),
        "Execution reason contradiction",
    )
    runtime = report.runtime
    require(
        (runtime.code_revision is None) == (runtime.code_reason is not None),
        "Revision needs missing reason",
    )
    require(
        (runtime.code_dirty is None) == (runtime.dirty_reason is not None),
        "Dirty state needs missing reason",
    )
    require(
        (runtime.source_digest is None) == (runtime.source_reason is not None),
        "Source identity needs missing reason",
    )
    require(
        (runtime.environment_digest is None)
        == (runtime.environment_reason is not None),
        "Environment needs missing reason",
    )
    require(
        len({r.registry_id for r in report.registries}) == len(report.registries),
        "Duplicate registries",
    )
    for registry in report.registries:
        require(
            (registry.digest is None) == (registry.missing_reason is not None),
            "Registry needs missing reason",
        )
    require(
        (report.input_lineage is None) == (report.input_reason is not None),
        "Input lineage needs missing reason",
    )
    lineage = report.input_lineage
    if lineage is not None:
        require(
            lineage.original_file_sha256 == report.original_file_sha256,
            "Original file identity mismatch",
        )
        require(
            lineage.source_points == lineage.parsed_points + lineage.rejected_points,
            "Point counts disagree",
        )
        require(
            lineage.analysed_points <= lineage.parsed_points,
            "Analysed points exceed parsed count",
        )
        require(
            lineage.source_points <= lineage.effective_limits.max_source_points,
            "Source budget exceeded",
        )
        require(
            lineage.analysed_points <= lineage.effective_limits.max_analysed_points,
            "Analysis budget exceeded",
        )
        require(
            lineage.transform.source_units == report.request.input.units,
            "Transform units mismatch",
        )
        require(
            lineage.transform.axes == report.request.input.axes,
            "Transform axes mismatch",
        )
        require(
            lineage.transform_digest
            == digest(lineage.transform.model_dump(mode="json")),
            "Transform digest mismatch",
        )
        sample = lineage.sampling
        if sample.method == "all":
            require(
                sample.seed is None and sample.source_indices_sha256 is None,
                "All-points sampling cannot claim selection",
            )
            require(
                lineage.parsed_points == lineage.analysed_points,
                "All-points count mismatch",
            )
            require(
                lineage.normalized_xyz_sha256 == lineage.analysed_xyz_sha256,
                "All-points hash mismatch",
            )
        else:
            require(
                sample.seed is not None and sample.source_indices_sha256 is not None,
                "Sampling identity missing",
            )
            require(
                lineage.analysed_points < lineage.parsed_points,
                "Sampling must reduce point count",
            )
    by_id = {q.quantity_id: q for q in report.quantities}
    by_name = {q.name: q for q in report.quantities}
    require(
        len(by_id) == len(report.quantities) == len(by_name),
        "Duplicate quantity IDs or names",
    )
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(identifier: str) -> None:
        require(identifier not in visiting, "Dependency cycle")
        if identifier in visited:
            return
        visiting.add(identifier)
        q = by_id[identifier]
        require(
            len(set(q.dependencies)) == len(q.dependencies), "Duplicate dependencies"
        )
        for dep in q.dependencies:
            require(dep in by_id, "Missing dependency")
            visit(dep)
        visiting.remove(identifier)
        visited.add(identifier)

    for name in report.request.requested_quantities:
        if name in by_name:
            visit(by_name[name].quantity_id)
    require(
        visited == set(by_id),
        "Unrequested quantity is not an intermediate dependency",
    )

    for q in report.quantities:
        expected = UNITS_POOLS.get(q.name)
        if expected is not None:
            require((q.unit, q.pool) == expected, "Quantity units or pool mismatch")
        else:
            require(
                q.unit == "kg CO2e"
                and q.pool in {"aboveground_carbon", "total_biomass_carbon"},
                "CO2 stock pool mismatch",
            )
        has_value = q.status in {"accepted", "provisional"}
        require(
            has_value == (q.value is not None), "Quantity status/value contradiction"
        )
        require(
            q.status == "accepted" or bool(q.reasons),
            "Nonaccepted quantity needs reason",
        )
        if has_value and q.name not in {
            "observed_vertical_extent",
            "agb",
            "bgb",
            "aboveground_carbon",
            "total_biomass_carbon",
            "co2eq_stock",
        }:
            require(
                q.value is not None and q.value > 0,
                "Measured size or density must be positive",
            )
        for diagnostic in q.diagnostics:
            require(
                (diagnostic.value is None) == (diagnostic.missing_reason is not None),
                "Diagnostic missing reason contradiction",
            )
        for reason in q.reasons:
            require(
                set(reason.upstream_ids) <= set(q.dependencies),
                "Upstream reasons must refer to dependencies",
            )
        deps = [by_id[identifier] for identifier in q.dependencies]
        unavailable = [
            d.quantity_id for d in deps if d.status in {"refused", "unsupported"}
        ]
        provisional = [d.quantity_id for d in deps if d.status == "provisional"]
        if unavailable:
            require(not has_value, "Unavailable dependency cannot produce a value")
            require(
                any(
                    r.code == "DEPENDENCY_UNAVAILABLE"
                    and set(unavailable) <= set(r.upstream_ids)
                    for r in q.reasons
                ),
                "Unavailable dependency reason missing",
            )
        elif provisional:
            require(q.status != "accepted", "Provisional dependency cannot be promoted")
            if has_value:
                require(
                    any(
                        r.code == "DEPENDENCY_PROVISIONAL"
                        and set(provisional) <= set(r.upstream_ids)
                        for r in q.reasons
                    ),
                    "Provisional dependency reason missing",
                )
        required = DEPENDENCIES.get(q.name, set())
        if q.name == "co2eq_stock":
            required = {
                "aboveground_carbon"
                if q.pool == "aboveground_carbon"
                else "total_biomass_carbon"
            }
        if has_value:
            require(
                required <= {d.name for d in deps},
                "Mandatory formula dependency missing",
            )
            if q.status == "accepted":
                require(
                    runtime.code_revision is not None
                    and runtime.environment_digest is not None
                    and runtime.code_dirty is not None,
                    "Unknown runtime cannot support accepted quantities",
                )
                require(
                    not runtime.code_dirty or runtime.source_digest is not None,
                    "Dirty source identity missing",
                )
                if q.name in DEPENDENCIES or q.name == "co2eq_stock":
                    require(
                        bool(report.registries)
                        and all(r.digest is not None for r in report.registries),
                        "Accepted derivation needs known registry identity",
                    )
    if report.execution == "completed":
        require(
            lineage is not None and lineage.analysed_points > 0,
            "Completed report requires analysed input",
        )
        require(
            set(report.request.requested_quantities) <= set(by_name),
            "Missing requested quantity",
        )
        statuses = [
            by_name[name].status for name in report.request.requested_quantities
        ]
        accepted = statuses.count("accepted")
        expected_complete = (
            "complete"
            if accepted == len(statuses)
            else "partial"
            if accepted
            else "refused"
        )
        require(report.completeness == expected_complete, "Completeness mismatch")
    else:
        require(
            report.completeness is None and not report.aggregates,
            "Failed/interrupted report cannot have final completeness or totals",
        )
        require(
            all(q.value is None for q in report.quantities),
            "Execution failure cannot publish final quantities",
        )
    aggregate_ids = {a.aggregate_id for a in report.aggregates}
    require(
        len(aggregate_ids) == len(report.aggregates)
        and not aggregate_ids.intersection(by_id),
        "Duplicate aggregate IDs",
    )
    for aggregate in report.aggregates:
        require(
            len(set(aggregate.member_ids)) == len(aggregate.member_ids),
            "Duplicate aggregate members",
        )
        require(
            all(member in by_id for member in aggregate.member_ids),
            "Unknown aggregate member",
        )
        members = [by_id[identifier] for identifier in aggregate.member_ids]
        require(aggregate.pool != "none", "Geometry is not a biomass total")
        require(
            all(
                q.status == "accepted"
                and q.unit == aggregate.unit
                and q.pool == aggregate.pool
                and q.method == aggregate.method
                for q in members
            ),
            "Incompatible aggregate members",
        )
        total = math.fsum(q.value for q in members if q.value is not None)
        require(
            abs(aggregate.value - total) <= 1e-10 * max(1, abs(total)),
            "Aggregate value mismatch",
        )
