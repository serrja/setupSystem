from __future__ import annotations

from pydantic import Field
from setup_system_plugin_hyprlock.configuration.defaults import EXECUTABLE

from setup_system.sdk.configuration import ExecutableSettings
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    fade_on_empty: bool = Field(
        description="Fade the lock-screen input while no password characters have been entered.",
        default=False,
        title="Fade empty password field",
    )

    executable: PathAbs = Field(
        default=EXECUTABLE, description="Absolute path of the local program."
    )
