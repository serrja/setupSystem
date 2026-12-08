"""Editable GitHub CLI preferences."""

from __future__ import annotations

from pydantic import Field

from setup_system.sdk.configuration import ExecutableSettings
from setup_system.sdk.types import PathAbs
from setup_system_plugin_gh.configuration.defaults import ENTERPRISE_HOST, EXECUTABLE


class Settings(ExecutableSettings):
    executable: PathAbs = Field(
        default=EXECUTABLE, description="Absolute path of the local program."
    )

    enterprise_host: str = Field(
        default=ENTERPRISE_HOST,
        max_length=253,
        pattern=r"^$|^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]([a-z0-9-]*[a-z0-9])?$",
        title="Approved enterprise host",
        description="Enter the exact GitHub Enterprise DNS hostname you intend to use.",
    )
