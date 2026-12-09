"""Configurable HTTPS artifact transfer bounds."""

from __future__ import annotations

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from setup_system.errors.catalog import ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED
from setup_system.sdk.errors import invalid
from setup_system.sdk.types import PositiveFloatValue, PositiveIntValue
from setup_system.types.release_url import ReleaseUrl


class DownloadSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_DOWNLOAD_", extra="forbid", hide_input_in_errors=True
    )

    allowed_origins: tuple[ReleaseUrl, ...] = Field(min_length=1)
    timeout_seconds: PositiveFloatValue
    maximum_bytes: PositiveIntValue
    chunk_bytes: PositiveIntValue
    redirect_limit: PositiveIntValue
    max_attempts: PositiveIntValue
    retry_delay: PositiveFloatValue
    max_retry_delay: PositiveFloatValue
    total_timeout_seconds: PositiveFloatValue
    transfer_budget: PositiveIntValue
    transfer_chunk_bytes: PositiveIntValue

    @field_validator("allowed_origins")
    @classmethod
    def origin_only(cls, values: tuple[ReleaseUrl, ...]) -> tuple[ReleaseUrl, ...]:
        if any(value.path not in ("", "/") or value.query is not None for value in values):
            raise invalid(ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED)
        return values
