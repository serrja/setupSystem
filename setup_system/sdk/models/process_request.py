from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from setup_system.sdk.errors import (
    ERROR_PROCESS_ARGV_INVALID,
    ERROR_PROCESS_ENVIRONMENT_INVALID,
    invalid,
)
from setup_system.sdk.types import PathAbs, PositiveFloatValue, PositiveIntValue


class ProcessRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    argv: Annotated[tuple[str, ...], Field(min_length=1, repr=False)]
    cwd: PathAbs | None = Field(default=None, repr=False)
    env: dict[str, str] | None = Field(default=None, repr=False)
    stdin: bytes | None = Field(default=None, repr=False)
    timeout_seconds: PositiveFloatValue | None = None
    capture_limit_bytes: PositiveIntValue | None = None
    terminate_grace_seconds: PositiveFloatValue | None = None
    capture: bool = True
    check: bool = False

    @field_validator("argv")
    @classmethod
    def validate_argv(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value[0] or any("\x00" in item for item in value):
            raise invalid(ERROR_PROCESS_ARGV_INVALID)
        return value

    @field_validator("env")
    @classmethod
    def validate_env(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is not None:
            for key, item in value.items():
                if not key or "=" in key or "\x00" in key or "\x00" in item:
                    raise invalid(ERROR_PROCESS_ENVIRONMENT_INVALID)
        return value
