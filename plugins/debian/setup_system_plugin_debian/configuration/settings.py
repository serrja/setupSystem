from __future__ import annotations

from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import PluginSettings, plugin_env_prefix
from setup_system.sdk.types import PositiveFloatValue, PositiveIntValue


class Settings(PluginSettings):
    """Settings for this extension."""

    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("debian"))

    release_hosts: frozenset[str]
    release_metadata_max_bytes: PositiveIntValue
    release_archive_max_bytes: PositiveIntValue
    release_download_timeout: PositiveFloatValue
    apt_metadata_batch: PositiveIntValue
    apt_index_timeout: PositiveFloatValue
    apt_source_max_bytes: PositiveIntValue
