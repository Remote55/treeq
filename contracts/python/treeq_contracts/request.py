"""Explicit input declaration for the first isolated-tree protocol."""

from typing import Literal, Self

from pydantic import Field, StrictBool, model_validator

from .canonical import canonical_bytes
from .scalars import ContractModel, FiniteNumber, Identifier, Text

QuantityName = Literal[
    "dbh",
    "total_height",
    "observed_vertical_extent",
    "wood_density",
    "agb",
    "bgb",
    "aboveground_carbon",
    "total_biomass_carbon",
    "co2eq_stock",
]


class DatumDeclaration(ContractModel):
    strategy: Literal["explicit", "estimate"]
    source_z: FiniteNumber | None
    source_reference: Text | None
    estimator: Literal["lowest-populated-bin.v1"] | None

    @model_validator(mode="after")
    def check_strategy(self) -> Self:
        explicit = self.strategy == "explicit"
        if explicit != (
            self.source_z is not None and self.source_reference is not None
        ):
            raise ValueError(
                "Explicit datum requires source-coordinate value and reference"
            )
        if explicit and self.estimator is not None:
            raise ValueError("Explicit datum cannot also be estimated")
        if not explicit and (
            self.source_z is not None
            or self.source_reference is not None
            or self.estimator is None
        ):
            raise ValueError(
                "Estimation must be an explicit opt-in without a supplied datum"
            )
        return self


class InputDeclaration(ContractModel):
    mode: Literal["isolated_tree"]
    format: Literal["ply"]
    units: Literal["m", "cm"]
    axes: Literal["xyz_z_up"]
    isolated_tree_declared: StrictBool
    acquisition: Literal["tls", "unknown"]
    leaf_state: Literal["leaf_on", "leaf_off", "unknown"]
    datum: DatumDeclaration

    @model_validator(mode="after")
    def require_isolated_declaration(self) -> Self:
        if not self.isolated_tree_declared:
            raise ValueError("An isolated-tree declaration is required")
        return self


class RunRequest(ContractModel):
    schema_version: Literal["treeq.run-request.v2"]
    protocol_version: Literal["treeq.isolated-tree.v1"]
    request_id: Identifier
    input: InputDeclaration
    requested_quantities: list[QuantityName] = Field(min_length=1, max_length=9)

    @model_validator(mode="after")
    def check_request(self) -> Self:
        if len(set(self.requested_quantities)) != len(self.requested_quantities):
            raise ValueError("Requested quantities must be unique")
        canonical_bytes(self.model_dump(mode="json"))
        return self
