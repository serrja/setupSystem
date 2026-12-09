from __future__ import annotations

from pydantic import AnyHttpUrl, Field
from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("python"))

    type_checker: bool = Field(
        title="Install basedpyright",
        description="Add the Python language server and checker alongside Ruff.",
    )

    executable: PathAbs = Field(description="Absolute path of the local program.")

    uv_executable: PathAbs
    index_url: AnyHttpUrl
    lock_max_bytes: int = Field(gt=0)
