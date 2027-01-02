"""Scalar semantics shared by legacy transport and reporting policy."""

from typing import Annotated

from pydantic import BeforeValidator, Field


def _json_integer(value: object) -> int:
    # JSON 1 and 1.0 have the same numeric meaning. Strings and booleans do not.
    if isinstance(value, bool):
        raise ValueError("Expected an integer number, not a boolean")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    raise ValueError("Expected an integer number")


JsonInteger = Annotated[
    int, Field(ge=0, le=9_007_199_254_740_991), BeforeValidator(_json_integer)
]
