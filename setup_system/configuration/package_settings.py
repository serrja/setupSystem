"""Managed Python environment connection preferences."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

from setup_system.sdk.types import PathAbs, PositiveFloatValue
from setup_system.types.version_specifier import VersionSpecifier


class PackageSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_PACKAGE_", extra="forbid", hide_input_in_errors=True
    )

    uv_executable: PathAbs
    uv_version_specifier: VersionSpecifier
    uv_version_timeout: PositiveFloatValue
    preflight_timeout: PositiveFloatValue
