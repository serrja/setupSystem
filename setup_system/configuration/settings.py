"""Portable host preferences."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from setup_system.sdk.types import PathAbs, PositiveFloatValue, PositiveIntValue


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_",
        env_nested_delimiter="__",
        extra="forbid",
        hide_input_in_errors=True,
    )

    config_dir: PathAbs | None = None
    data_dir: PathAbs | None = None
    cache_dir: PathAbs | None = None
    providers: dict[str, str] = Field(default_factory=dict)
    ui_clear_on_exit: bool
    ui_choice_page_size: PositiveIntValue
    ui_choice_debounce_seconds: PositiveFloatValue
