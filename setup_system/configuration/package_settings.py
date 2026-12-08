"""Managed Python environment connection preferences."""

from __future__ import annotations

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from setup_system.configuration import defaults
from setup_system.sdk.types import PathAbs, PositiveFloatValue
from setup_system.types.version_specifier import VersionSpecifier


class PackageSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_PACKAGE_", extra="forbid", hide_input_in_errors=True
    )

    uv_executable: PathAbs | None = Field(
        default=defaults.PACKAGE_UV_EXECUTABLE,
        validation_alias=AliasChoices("SETUP_SYSTEM_PACKAGE_UV_EXECUTABLE", "SETUP_SYSTEM_UV"),
    )
    uv_version_specifier: VersionSpecifier = defaults.PACKAGE_UV_VERSION_SPECIFIER
    uv_version_timeout: PositiveFloatValue = defaults.PACKAGE_UV_VERSION_TIMEOUT
    preflight_timeout: PositiveFloatValue = defaults.PACKAGE_PREFLIGHT_TIMEOUT
