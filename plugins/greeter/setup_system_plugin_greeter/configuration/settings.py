from __future__ import annotations

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    """Settings for this extension."""

    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("greeter"))

    executable: PathAbs = Field(description="Absolute path of the local program.")
