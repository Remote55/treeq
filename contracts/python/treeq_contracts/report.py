"""Run report structure; semantics are shared via explicit browser rules."""

from typing import Literal, Self

from pydantic import Field, StrictBool, model_validator

from .request import QuantityName, RunRequest
from .scalars import (
    Commit,
    ContractModel,
    FiniteNumber,
    Identifier,
    JsonInteger,
    NonnegativeNumber,
    ReasonCode,
    Sha256,
    Text,
)

Pool = Literal[
    "none",
    "aboveground_biomass",
    "belowground_biomass",
    "aboveground_carbon",
    "total_biomass_carbon",
]
Unit = Literal["cm", "m", "kg/m3", "kg", "kg C", "kg CO2e"]


class MethodRef(ContractModel):
    method_id: Identifier
    version: Text


class Reason(ContractModel):
    code: ReasonCode
    upstream_ids: list[Identifier] = Field(max_length=9)


class Diagnostic(ContractModel):
    name: Identifier
    value: FiniteNumber | None
    unit: Text | None
    missing_reason: ReasonCode | None


class Quantity(ContractModel):
    quantity_id: Identifier
    name: QuantityName
    value: NonnegativeNumber | None
    unit: Unit
    pool: Pool
    status: Literal["accepted", "provisional", "refused", "unsupported"]
    reasons: list[Reason] = Field(max_length=50)
    dependencies: list[Identifier] = Field(max_length=9)
    method: MethodRef
    source_refs: list[Text] = Field(min_length=1, max_length=50)
    assumptions: list[Text] = Field(max_length=50)
    diagnostics: list[Diagnostic] = Field(max_length=50)


class Aggregate(ContractModel):
    aggregate_id: Identifier
    member_ids: list[Identifier] = Field(min_length=1, max_length=9)
    value: NonnegativeNumber
    unit: Unit
    pool: Pool
    method: MethodRef


class RuntimeIdentity(ContractModel):
    code_revision: Commit | None
    code_reason: ReasonCode | None
    code_dirty: StrictBool | None
    dirty_reason: ReasonCode | None
    source_digest: Sha256 | None
    source_reason: ReasonCode | None
    environment_digest: Sha256 | None
    environment_reason: ReasonCode | None
    platform: Text


class RegistryIdentity(ContractModel):
    registry_id: Identifier
    digest: Sha256 | None
    missing_reason: ReasonCode | None


class Transform(ContractModel):
    version: Literal["treeq.transform.v1"]
    source_units: Literal["m", "cm"]
    axes: Literal["xyz_z_up"]
    target_units: Literal["m"]


class Sampling(ContractModel):
    method: Literal["all", "reservoir.v1"]
    seed: JsonInteger | None
    source_indices_sha256: Sha256 | None


class EffectiveLimits(ContractModel):
    max_source_points: JsonInteger = Field(gt=0)
    max_analysed_points: JsonInteger = Field(gt=0)


class InputLineage(ContractModel):
    original_file_sha256: Sha256
    source_points: JsonInteger
    parsed_points: JsonInteger
    rejected_points: JsonInteger
    analysed_points: JsonInteger
    normalized_xyz_sha256: Sha256
    analysed_xyz_sha256: Sha256
    transform: Transform
    transform_digest: Sha256
    sampling: Sampling
    effective_limits: EffectiveLimits


class RunReport(ContractModel):
    schema_version: Literal["treeq.run-report.v2"]
    original_file_sha256: Sha256
    run_id: Identifier
    parent_run_id: Identifier | None
    request: RunRequest
    request_digest: Sha256
    protocol_digest: Sha256
    runtime: RuntimeIdentity
    registries: list[RegistryIdentity] = Field(max_length=20)
    started_at_unix_ms: JsonInteger
    finished_at_unix_ms: JsonInteger
    execution: Literal["completed", "failed", "interrupted"]
    execution_reason: ReasonCode | None
    completeness: Literal["complete", "partial", "refused"] | None
    input_lineage: InputLineage | None
    input_reason: ReasonCode | None
    quantities: list[Quantity] = Field(max_length=9)
    aggregates: list[Aggregate] = Field(max_length=9)
    limitations: list[ReasonCode] = Field(max_length=100)

    @model_validator(mode="after")
    def check_report(self) -> Self:
        from .semantics import validate_report

        validate_report(self)
        return self
