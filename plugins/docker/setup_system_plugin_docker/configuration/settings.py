from __future__ import annotations

from pydantic import Field
from pydantic_settings import SettingsConfigDict
from setup_system_plugin_docker.enums import EngineMode

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("docker"))

    mode: EngineMode = Field(
        title="Daemon mode",
        description="Rootful socket access grants root-equivalent control. Review the mode action "
        "to select an Engine. Saving this preference does not start a daemon or grant access.",
    )

    executable: PathAbs = Field(description="Absolute path of the local program.")

    systemctl: PathAbs
    rootless_socket: PathAbs
    rootful_socket: PathAbs
