"""Portable host preferences."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator

from setup_system.sdk.paths import AppPathSettings


class Settings(AppPathSettings):
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    plugin_dotenv: Path | None = None
    providers: dict[str, str] = Field(default_factory=dict)
    uv: Path | None = None

    @field_validator("plugin_dotenv", "uv")
    @classmethod
    def absolute_path(cls, value: Path | None) -> Path | None:
        if value is not None and (not value.is_absolute() or ".." in value.parts):
            raise ValueError("Select an absolute path")
        return value
