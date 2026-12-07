"""Data-only subprocess contracts. Raw fields are not safe to log or serialize."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class CancellationPolicy(StrEnum):
    TERMINATE = "terminate"
    SAFE_BOUNDARY = "safe_boundary"


class ProcessChannel(StrEnum):
    STDOUT = "stdout"
    STDERR = "stderr"


class ProcessRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    argv: Annotated[tuple[str, ...], Field(min_length=1, repr=False)]
    cwd: Path | None = Field(default=None, repr=False)
    env: dict[str, str] | None = Field(default=None, repr=False)
    stdin: bytes | None = Field(default=None, repr=False)
    timeout_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = None
    capture: bool = True
    check: bool = False

    @field_validator("argv")
    @classmethod
    def validate_argv(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value[0] or any("\x00" in item for item in value):
            raise ValueError("An executable is required and arguments must not contain NUL")
        return value

    @field_validator("cwd")
    @classmethod
    def validate_cwd(cls, value: Path | None) -> Path | None:
        if value is not None and not value.is_absolute():
            raise ValueError("cwd must be an absolute path")
        return value

    @field_validator("env")
    @classmethod
    def validate_env(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is not None:
            for key, item in value.items():
                if not key or "=" in key or "\x00" in key or "\x00" in item:
                    raise ValueError("Invalid subprocess environment entry")
        return value


class ProcessResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    pid: Annotated[int, Field(gt=0)]
    returncode: int
    stdout: bytes | None = Field(repr=False)
    stderr: bytes | None = Field(repr=False)
    duration_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]


class ProcessOutput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    channel: ProcessChannel
    chunk: Annotated[bytes, Field(min_length=1, repr=False)]


class ProcessSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_PROCESS_", extra="forbid", hide_input_in_errors=True
    )

    capture_limit_bytes: Annotated[int, Field(gt=0)] = 8 * 1024 * 1024
    chunk_size_bytes: Annotated[int, Field(gt=0, le=1024 * 1024)] = 64 * 1024
    reader_limit_bytes: Annotated[int, Field(gt=0)] = 64 * 1024
    terminate_grace_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 2.0
