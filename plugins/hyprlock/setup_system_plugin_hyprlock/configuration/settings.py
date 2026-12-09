from __future__ import annotations

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("hyprlock"))

    fade_on_empty: bool = Field(
        description="Fade the lock-screen input while no password characters have been entered.",
        title="Fade empty password field",
    )

    executable: PathAbs = Field(description="Absolute path of the local program.")

    input_width: int = Field(gt=0)
    input_height: int = Field(gt=0)
    background: str = Field(pattern=r"^[0-9a-fA-F]{6}$")
    outline: str = Field(pattern=r"^[0-9a-fA-F]{6}$")
    foreground: str = Field(pattern=r"^[0-9a-fA-F]{6}$")
