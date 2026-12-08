"""Configurable HTTPS artifact transfer bounds."""

from __future__ import annotations

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from setup_system.configuration import defaults
from setup_system.errors.catalog import ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED
from setup_system.sdk.errors import invalid
from setup_system.sdk.types import PositiveFloatValue, PositiveIntValue
from setup_system.types.release_url import ReleaseUrl, release_url


class DownloadSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_DOWNLOAD_", extra="forbid", hide_input_in_errors=True
    )

    allowed_origins: tuple[ReleaseUrl, ...] = Field(
        default_factory=lambda: tuple(
            release_url.validate_python(url) for url in defaults.DOWNLOAD_ALLOWED_ORIGINS
        ),
        min_length=1,
    )
    timeout_seconds: PositiveFloatValue = defaults.DOWNLOAD_TIMEOUT_SECONDS
    maximum_bytes: PositiveIntValue = defaults.DOWNLOAD_MAXIMUM_BYTES
    chunk_bytes: PositiveIntValue = defaults.DOWNLOAD_CHUNK_BYTES
    redirect_limit: PositiveIntValue = defaults.DOWNLOAD_REDIRECT_LIMIT
    max_attempts: PositiveIntValue = defaults.DOWNLOAD_MAX_ATTEMPTS
    retry_delay: PositiveFloatValue = defaults.DOWNLOAD_RETRY_DELAY
    max_retry_delay: PositiveFloatValue = defaults.DOWNLOAD_MAX_DELAY

    @field_validator("allowed_origins")
    @classmethod
    def origin_only(cls, values: tuple[ReleaseUrl, ...]) -> tuple[ReleaseUrl, ...]:
        if any(value.path not in ("", "/") or value.query is not None for value in values):
            raise invalid(ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED)
        return values
