from __future__ import annotations

from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import PluginSettings, plugin_env_prefix


class Settings(PluginSettings):
    """Settings for this extension."""

    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("regional"))
