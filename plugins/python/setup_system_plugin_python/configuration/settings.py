from __future__ import annotations

from pydantic import Field
from setup_system_plugin_python.configuration.defaults import EXECUTABLE

from setup_system.sdk.configuration import ExecutableSettings
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    type_checker: bool = Field(
        default=True,
        title="Install basedpyright",
        description="Add the Python language server and checker alongside Ruff.",
    )

    executable: PathAbs = Field(
        default=EXECUTABLE, description="Absolute path of the local program."
    )
