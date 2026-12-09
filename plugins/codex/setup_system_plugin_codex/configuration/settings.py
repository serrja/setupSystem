from __future__ import annotations

from typing import Literal

from pydantic import AnyHttpUrl, Field
from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs, PositiveFloatValue, PositiveIntValue


class Settings(ExecutableSettings):
    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("codex"))

    permission: Literal["inherit", "read-only", "workspace-write", ":read-only", ":workspace"] = (
        Field(
            description="Set Codex permissions or inherit the existing choice.",
            title="Sandbox or named permission profile",
        )
    )
    approval: Literal["inherit", "on-request"] = Field(
        description="Choose when the Codex client requests approval for commands.",
        title="Approval policy",
    )
    model: str | None = Field(
        description="Select a model reported by the installed Codex client.",
        default=None,
        max_length=160,
        title="Model",
        json_schema_extra={"ui": {"choice_provider": "models"}},
    )
    effort: str | None = Field(
        description="Select a reasoning effort supported by the active model.",
        default=None,
        max_length=64,
        title="Reasoning effort",
        json_schema_extra={"ui": {"choice_provider": "efforts", "depends_on": ["model"]}},
    )
    instructions_max_bytes: int = Field(
        gt=0, description="Maximum bytes in a reviewed instruction document."
    )

    executable: PathAbs = Field(description="Absolute path of the local program.")

    config_home: PathAbs
    release_api: AnyHttpUrl
    release_hosts: frozenset[str]
    release_metadata_max_bytes: PositiveIntValue
    release_evidence_max_bytes: PositiveIntValue
    release_archive_max_bytes: PositiveIntValue
    release_binary_max_bytes: PositiveIntValue
    release_download_timeout: PositiveFloatValue
