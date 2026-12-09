from __future__ import annotations

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs


class Settings(ExecutableSettings):
    """Settings for this extension."""

    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("zsh"))

    executable: PathAbs = Field(description="Absolute path of the local program.")

    history_size: int = Field(gt=0, description="Maximum in-memory Zsh history entries.")
    save_history: int = Field(gt=0, description="Maximum saved Zsh history entries.")
    terminal: str = Field(
        pattern=r"^[a-zA-Z0-9._+-]+$", description="Terminal type for startup verification."
    )

    script_executable: PathAbs

    completion_directory: PathAbs | None = None
    module_directory: PathAbs | None = None
