from __future__ import annotations

from pydantic import Field
from setup_system_plugin_docker.configuration.defaults import EXECUTABLE
from setup_system_plugin_docker.enums import EngineMode

from setup_system.sdk.configuration import ExecutableSettings
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    mode: EngineMode = Field(
        default=EngineMode.ROOTLESS,
        title="Daemon mode",
        description="Rootful socket access grants root-equivalent control. Review the mode action "
        "to select an Engine. Saving this preference does not start a daemon or grant access.",
    )

    executable: PathAbs = Field(
        default=EXECUTABLE, description="Absolute path of the local program."
    )
