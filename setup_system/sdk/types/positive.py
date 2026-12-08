"""Reusable numeric constraints and stable validation errors."""

from __future__ import annotations

import math
from typing import Annotated

from pydantic import Field, ValidatorFunctionWrapHandler, WrapValidator
from pydantic_core import ValidationError

from setup_system.sdk.errors import ERROR_NAME_MUST_BE_POSITIVE, invalid


def positive_integer(value: object, handler: ValidatorFunctionWrapHandler) -> int:
    try:
        result: object = handler(value)
    except ValidationError:
        raise invalid(ERROR_NAME_MUST_BE_POSITIVE) from None
    if isinstance(value, bool) or isinstance(value, float) or not isinstance(result, int):
        raise invalid(ERROR_NAME_MUST_BE_POSITIVE)
    if isinstance(value, str) and not value.strip().isdecimal():
        raise invalid(ERROR_NAME_MUST_BE_POSITIVE)
    return result


def positive_float(value: object, handler: ValidatorFunctionWrapHandler) -> float:
    if isinstance(value, bool):
        raise invalid(ERROR_NAME_MUST_BE_POSITIVE)
    try:
        result: object = handler(value)
    except ValidationError:
        raise invalid(ERROR_NAME_MUST_BE_POSITIVE) from None
    if not isinstance(result, float) or not math.isfinite(result):
        raise invalid(ERROR_NAME_MUST_BE_POSITIVE)
    return result


PositiveIntValue = Annotated[int, Field(gt=0), WrapValidator(positive_integer)]
PositiveFloatValue = Annotated[
    float, Field(gt=0, allow_inf_nan=False), WrapValidator(positive_float)
]
