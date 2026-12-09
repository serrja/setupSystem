from __future__ import annotations

from typing import Annotated

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs, PositiveFloatValue, PositiveIntValue


class Settings(ExecutableSettings):
    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("hyprland"))

    effects: bool = Field(
        description="Enable the compositor effects when writing the Hyprland configuration.",
        title="Compositor effects",
    )
    rounding: int = Field(
        description="Set the corner radius in pixels.",
        ge=0,
        le=24,
        title="Window corner radius",
    )
    keyboard: list[Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,15}$")]] = Field(
        min_length=1,
        max_length=4,
        title="Session keyboard layouts",
        description="Select up to four XKB layouts. The first is the session default.",
        json_schema_extra={"ui": {"widget": "selection_list", "choice_provider": "keyboard"}},
    )

    executable: PathAbs = Field(description="Absolute path of the local program.")

    hyprctl: PathAbs
    ipc_capture_bytes: PositiveIntValue
    preview_seconds: PositiveFloatValue
    settle_seconds: PositiveFloatValue
    poll_seconds: PositiveFloatValue
    restore_grace_seconds: PositiveFloatValue
