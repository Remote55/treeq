"""Apply a conservative reporting policy without rewriting legacy evidence."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.schemas.legacy_assessment import (
    ASSESSED_QUANTITIES,
    QUANTITY_DEFINITIONS,
    LegacyAssessedEntity,
    LegacyAssessment,
    LegacyAssessmentQuantity,
    LegacyRecordedExclusion,
    QuantityName,
)

if TYPE_CHECKING:
    from app.schemas.analyze import AnalyzeResponse


def _assess_quantity(name: QuantityName, value: float | None) -> LegacyAssessmentQuantity:
    unit, source_field = QUANTITY_DEFINITIONS[name]
    if name in {"dbh", "height"} and value is not None and value <= 0:
        return LegacyAssessmentQuantity(
            name=name,
            unit=unit,
            value=None,
            status="refused",
            reason_codes=["NON_POSITIVE_LEGACY_MEASUREMENT"],
            source_field=source_field,
        )
    if value is None:
        return LegacyAssessmentQuantity(
            name=name,
            unit=unit,
            value=None,
            status="refused",
            reason_codes=["NOT_REPORTED_IN_LEGACY"],
            source_field=source_field,
        )
    return LegacyAssessmentQuantity(
        name=name,
        unit=unit,
        value=value,
        status="provisional",
        reason_codes=["LEGACY_PROTOCOL_CONTEXT_UNRECORDED"],
        source_field=source_field,
    )


def build_legacy_assessment(response: AnalyzeResponse) -> LegacyAssessment:
    """Assess an already validated, completed legacy response.

    Each reported quantity is preserved independently. Legacy responses do
    not record the dependency graph needed to recompute downstream validity.
    Keeping a reported carbon value provisional does not authorize calculating
    new carbon from refused geometry or establish a suitable biomass method.
    """
    if response.metadata.status != "ok":
        raise ValueError("Assessment requires a completed legacy response")
    entities = [
        LegacyAssessedEntity(
            tree_id=tree.tree_id,
            quantities=[
                _assess_quantity("dbh", tree.dbh_cm),
                _assess_quantity("height", tree.height_m),
                _assess_quantity("carbon_stock", tree.carbon_kg),
                _assess_quantity("co2_stock_mass", tree.co2eq_kg),
            ],
        )
        for tree in response.trees
    ]
    recorded = response.diagnostics.excluded_segments if response.diagnostics else None
    exclusions = None if recorded is None else [
        LegacyRecordedExclusion(
            tree_id=item.tree_id, stage=item.stage, reason_code=item.reason_code
        )
        for item in recorded
    ]
    return LegacyAssessment(
        schema_version="treeq.legacy-assessment.v1",
        policy_version="legacy-reporting-policy.v1",
        status_origin="legacy_adapter",
        execution="completed",
        assessed_quantities=list(ASSESSED_QUANTITIES),
        completeness="refused",
        entities=entities,
        legacy_exclusions=exclusions,
        primary_carbon_kg=None,
        primary_co2eq_kg=None,
    )
