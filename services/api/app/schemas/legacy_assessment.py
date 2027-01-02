"""Strict reporting policy for legacy values, not a scientific RunReport.

The adapter cannot establish accepted QC, model applicability, a dependency
graph or original-file lineage. Refused here means unavailable as a result
under this reporting policy, not a newly claimed ML rejection.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.primitives import JsonInteger as EntityId

LEGACY_ASSESSMENT_VERSION = "treeq.legacy-assessment.v1"
LEGACY_ASSESSMENT_POLICY = "legacy-reporting-policy.v1"

QuantityName = Literal["dbh", "height", "carbon_stock", "co2_stock_mass"]
QuantityUnit = Literal["cm", "m", "kg C", "kg CO2e"]
LegacySourceField = Literal["dbh_cm", "height_m", "carbon_kg", "co2eq_kg"]
AssessmentReason = Literal[
    "LEGACY_PROTOCOL_CONTEXT_UNRECORDED",
    "NOT_REPORTED_IN_LEGACY",
    "NON_POSITIVE_LEGACY_MEASUREMENT",
]

ASSESSED_QUANTITIES: tuple[QuantityName, ...] = (
    "dbh", "height", "carbon_stock", "co2_stock_mass"
)
QUANTITY_DEFINITIONS: dict[QuantityName, tuple[QuantityUnit, LegacySourceField]] = {
    "dbh": ("cm", "dbh_cm"),
    "height": ("m", "height_m"),
    "carbon_stock": ("kg C", "carbon_kg"),
    "co2_stock_mass": ("kg CO2e", "co2eq_kg"),
}


ReportedValue = Annotated[float, Field(ge=0)]


class AssessmentModel(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False, extra="forbid")


class LegacyAssessmentQuantity(AssessmentModel):
    name: QuantityName
    # Output units recorded by the legacy field, not verified input units.
    unit: QuantityUnit
    value: ReportedValue | None
    status: Literal["provisional", "refused"]
    reason_codes: list[AssessmentReason] = Field(min_length=1, max_length=1)
    # Field within the legacy tree row identified by the enclosing tree_id.
    source_field: LegacySourceField

    @model_validator(mode="after")
    def check_reporting_policy(self) -> Self:
        unit, source_field = QUANTITY_DEFINITIONS[self.name]
        if self.unit != unit or self.source_field != source_field:
            raise ValueError("Quantity unit or source field contradicts its name")
        geometry = self.name in {"dbh", "height"}
        if self.status == "provisional":
            if self.value is None or (geometry and self.value <= 0):
                raise ValueError("Provisional quantity requires a reportable legacy value")
            if self.reason_codes != ["LEGACY_PROTOCOL_CONTEXT_UNRECORDED"]:
                raise ValueError("Provisional legacy value must retain its provenance limitation")
        else:
            if self.value is not None:
                raise ValueError("Refused quantity cannot contain a value")
            reason = "NON_POSITIVE_LEGACY_MEASUREMENT" if geometry else "NOT_REPORTED_IN_LEGACY"
            if self.reason_codes != [reason]:
                raise ValueError("Refusal reason contradicts the legacy quantity policy")
        return self


class LegacyAssessedEntity(AssessmentModel):
    tree_id: EntityId
    quantities: list[LegacyAssessmentQuantity] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def check_scope(self) -> Self:
        if tuple(quantity.name for quantity in self.quantities) != ASSESSED_QUANTITIES:
            raise ValueError("Entity quantities must match the ordered assessment scope")
        return self


class LegacyRecordedExclusion(AssessmentModel):
    """A recorded segment exclusion, not invented independent quantity gates."""

    tree_id: EntityId
    stage: Literal["wood_leaf", "qsm"]
    reason_code: Literal["WOOD_EMPTY", "QSM_INVALID", "QSM_LOW_FIT_QUALITY"]

    @model_validator(mode="after")
    def check_stage(self) -> Self:
        expected = "wood_leaf" if self.reason_code == "WOOD_EMPTY" else "qsm"
        if self.stage != expected:
            raise ValueError("Recorded exclusion stage contradicts its reason")
        return self


class LegacyAssessment(AssessmentModel):
    schema_version: Literal["treeq.legacy-assessment.v1"]
    policy_version: Literal["legacy-reporting-policy.v1"]
    status_origin: Literal["legacy_adapter"]
    execution: Literal["completed"]
    # This is adapter scope, not an assertion about an unrecorded user request.
    assessed_quantities: list[QuantityName] = Field(min_length=4, max_length=4)
    # No quantity can be accepted by this policy. Even provisional-only or
    # empty results have no primary result; execution itself still completed.
    completeness: Literal["refused"]
    entities: list[LegacyAssessedEntity]
    # Null is unknown; [] means the producer recorded an empty exclusion list.
    legacy_exclusions: list[LegacyRecordedExclusion] | None
    primary_carbon_kg: None
    primary_co2eq_kg: None

    @model_validator(mode="after")
    def check_scope_and_ids(self) -> Self:
        if tuple(self.assessed_quantities) != ASSESSED_QUANTITIES:
            raise ValueError("Assessment scope must contain the four ordered legacy quantities")
        reported_ids = [entity.tree_id for entity in self.entities]
        if len(set(reported_ids)) != len(reported_ids):
            raise ValueError("Duplicate reported entity IDs")
        if self.legacy_exclusions is not None:
            excluded_ids = [item.tree_id for item in self.legacy_exclusions]
            if len(set(excluded_ids)) != len(excluded_ids):
                raise ValueError("Duplicate recorded exclusion IDs")
            if set(reported_ids) & set(excluded_ids):
                raise ValueError("Reported and recorded exclusion IDs overlap")
        return self
