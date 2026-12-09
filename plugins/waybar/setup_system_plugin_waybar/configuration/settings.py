from __future__ import annotations

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("waybar"))

    compact: bool = Field(
        description="Reduce the panel spacing and padding.", title="Compact top panel"
    )
    opacity: float = Field(
        description="Set the opacity of the panel background.",
        ge=0.75,
        le=1.0,
        allow_inf_nan=False,
        title="Panel opacity",
    )
    rounding: int = Field(
        description="Set the corner radius in pixels.",
        ge=0,
        le=24,
        title="Panel corner radius",
    )

    executable: PathAbs = Field(description="Absolute path of the local program.")

    compact_height: int = Field(gt=0, description="Height of the compact panel in pixels.")
    panel_height: int = Field(gt=0, description="Height of the standard panel in pixels.")
    spacing: int = Field(ge=0, description="Spacing between Waybar modules in pixels.")
