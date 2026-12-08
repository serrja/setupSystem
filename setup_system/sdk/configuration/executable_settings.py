"""Settings contract for extensions that expose a local executable."""

from __future__ import annotations

from pydantic import Field

from setup_system.sdk.configuration.plugin_settings import PluginSettings
from setup_system.sdk.types import PathAbs


class ExecutableSettings(PluginSettings):
    executable: PathAbs = Field(description="Absolute path of the local program.")
