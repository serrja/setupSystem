"""Process I/O budgets and shutdown grace period."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from setup_system.sdk.types import PositiveFloatValue, PositiveIntValue


class ProcessSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_PROCESS_", extra="forbid", hide_input_in_errors=True
    )

    capture_limit_bytes: PositiveIntValue
    chunk_size_bytes: Annotated[PositiveIntValue, Field(le=1024 * 1024)]
    reader_limit_bytes: PositiveIntValue
    terminate_grace_seconds: PositiveFloatValue
    command_timeout: PositiveFloatValue
    discard_stdout_budget: PositiveIntValue
