"""Path data has no filesystem or platformdirs side effects."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict
from pydantic_settings import BaseSettings, SettingsConfigDict


def _absolute(value: Path) -> Path:
    if not value.is_absolute():
        raise ValueError("Expected an absolute path; relative overrides are not supported")
    return value


AbsolutePath = Annotated[Path, AfterValidator(_absolute)]


class UserPaths(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    home: AbsolutePath
    config_dir: AbsolutePath
    data_dir: AbsolutePath
    cache_dir: AbsolutePath
    state_dir: AbsolutePath
    uses_xdg: bool


class AppPaths(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    config_dir: AbsolutePath
    data_dir: AbsolutePath
    cache_dir: AbsolutePath


class AppPathSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_", extra="forbid", hide_input_in_errors=True
    )

    config_dir: AbsolutePath | None = None
    data_dir: AbsolutePath | None = None
    cache_dir: AbsolutePath | None = None
