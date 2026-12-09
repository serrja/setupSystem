from __future__ import annotations

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("foot"))

    font_size: int = Field(
        description="Set the terminal font size in points when writing the Foot configuration.",
        ge=6,
        le=48,
        title="Terminal font size",
        json_schema_extra={"ui": {"units": "pt"}},
    )

    executable: PathAbs = Field(description="Absolute path of the local program.")

    font: str = Field(pattern=r"^[a-zA-Z0-9 _-]+$")
    horizontal_padding: int = Field(ge=0)
    vertical_padding: int = Field(ge=0)
    background: str = Field(pattern=r"^[0-9a-fA-F]{6}$")
    foreground: str = Field(pattern=r"^[0-9a-fA-F]{6}$")
