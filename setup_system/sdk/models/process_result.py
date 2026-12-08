from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class ProcessResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    pid: Annotated[int, Field(gt=0)]
    returncode: int
    stdout: bytes | None = Field(repr=False)
    stderr: bytes | None = Field(repr=False)
    duration_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
