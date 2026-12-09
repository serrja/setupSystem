from __future__ import annotations

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("git"))

    enterprise_host: str = Field(
        max_length=253,
        pattern=r"^$|^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]([a-z0-9-]*[a-z0-9])?$",
        title="Approved enterprise host",
        description="Enter the exact GitHub Enterprise DNS hostname you intend to use.",
    )

    executable: PathAbs = Field(description="Absolute path of the local program.")

    gh_executable: PathAbs
    ssh_executable: PathAbs
    keygen_executable: PathAbs
    command_max_bytes: int = Field(gt=0)
    config_max_bytes: int = Field(gt=0)

    style_sections: dict[str, dict[str, str]]
