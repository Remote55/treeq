"""JSON scalar rules shared with the generated browser boundary."""

import math
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StrictFloat

MAX_SAFE_INTEGER = 9_007_199_254_740_991


def json_integer(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Expected JSON integer number")
    if abs(value) > MAX_SAFE_INTEGER:
        raise ValueError("Integer exceeds the shared JSON range")
    if not math.isfinite(value) or int(value) != value:
        raise ValueError("Expected finite integer number")
    return int(value)


JsonInteger = Annotated[
    int, Field(ge=0, le=MAX_SAFE_INTEGER), BeforeValidator(json_integer)
]
FiniteNumber = Annotated[StrictFloat, Field(ge=-MAX_SAFE_INTEGER, le=MAX_SAFE_INTEGER)]
NonnegativeNumber = Annotated[FiniteNumber, Field(ge=0)]
Identifier = Annotated[
    str, Field(strict=True, pattern=r"^[A-Za-z][A-Za-z0-9_.:-]{0,79}$")
]
ReasonCode = Annotated[str, Field(strict=True, pattern=r"^[A-Z][A-Z0-9_]{0,79}$")]
Sha256 = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
Commit = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{40}$")]
Text = Annotated[str, Field(strict=True, min_length=1, max_length=500)]


class ContractModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
        validate_default=True,
        revalidate_instances="always",
    )
