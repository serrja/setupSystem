from __future__ import annotations

from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import PluginSettings, plugin_env_prefix
from setup_system.sdk.types import PositiveIntValue


class Settings(PluginSettings):
    """Settings for this extension."""

    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("linux"))

    authorization_capture_bytes: PositiveIntValue
    authorization_response_bytes: PositiveIntValue
    terminal_chunk_bytes: PositiveIntValue
