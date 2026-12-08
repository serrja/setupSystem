from __future__ import annotations

from pydantic import Field
from setup_system_plugin_foot.configuration.defaults import EXECUTABLE, FONT_SIZE

from setup_system.sdk.configuration import ExecutableSettings
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    font_size: int = Field(
        description="Set the terminal font size in points when writing the Foot configuration.",
        default=FONT_SIZE,
        ge=6,
        le=48,
        title="Terminal font size",
        json_schema_extra={"ui": {"units": "pt"}},
    )

    executable: PathAbs = Field(
        default=EXECUTABLE, description="Absolute path of the local program."
    )
