from __future__ import annotations

from pydantic import Field
from setup_system_plugin_greeter.configuration.defaults import EXECUTABLE

from setup_system.sdk.configuration import ExecutableSettings
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    """Settings for this extension."""

    executable: PathAbs = Field(
        default=EXECUTABLE, description="Absolute path of the local program."
    )
