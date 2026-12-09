from __future__ import annotations

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import PluginSettings, plugin_env_prefix


class Settings(PluginSettings):
    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("cleanup"))

    choice_limit: int = Field(
        gt=0,
        description="Maximum suggestions per search. Filter to see additional candidates.",
    )
