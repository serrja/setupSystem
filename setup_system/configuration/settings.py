"""Portable host preferences."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from setup_system.configuration import defaults
from setup_system.sdk.types import PathAbs


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_",
        env_nested_delimiter="__",
        extra="forbid",
        hide_input_in_errors=True,
    )

    config_dir: PathAbs | None = defaults.CONFIG_DIR
    data_dir: PathAbs | None = defaults.DATA_DIR
    cache_dir: PathAbs | None = defaults.CACHE_DIR
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = defaults.LOG_LEVEL
    plugin_dotenv: PathAbs | None = defaults.PLUGIN_DOTENV
    providers: dict[str, str] = Field(default_factory=dict)
    ui_clear_on_exit: bool = defaults.UI_CLEAR_ON_EXIT
