from __future__ import annotations

from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from setup_system.configuration import defaults
from setup_system.sdk.types import PositiveFloatValue, PositiveIntValue


class ProcessSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_PROCESS_", extra="forbid", hide_input_in_errors=True
    )

    capture_limit_bytes: PositiveIntValue = defaults.PROCESS_CAPTURE_LIMIT_BYTES
    chunk_size_bytes: Annotated[PositiveIntValue, Field(le=1024 * 1024)] = (
        defaults.PROCESS_CHUNK_SIZE_BYTES
    )
    reader_limit_bytes: PositiveIntValue = defaults.PROCESS_READER_LIMIT_BYTES
    terminate_grace_seconds: PositiveFloatValue = defaults.PROCESS_TERMINATE_GRACE_SECONDS
