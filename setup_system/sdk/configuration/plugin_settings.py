"""Shared configuration contract for extension settings."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from setup_system.sdk.types import PositiveFloatValue


class PluginSettings(BaseSettings):
    """Extension metadata owns the display name when no override is supplied."""

    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        env_parse_none_str="null",
        extra="forbid",
        hide_input_in_errors=True,
        frozen=True,
    )

    name: str | None = Field(default=None, description="Override the extension display name.")
    enabled: bool = Field(description="Make this extension available.")
    timeout_seconds: PositiveFloatValue = Field(description="Command timeout in seconds.")
