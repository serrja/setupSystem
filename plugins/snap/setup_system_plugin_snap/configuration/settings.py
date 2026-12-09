from __future__ import annotations

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import SettingsConfigDict
from setup_system_plugin_snap.models.catalog_entry import CatalogEntry

from setup_system.sdk.configuration import ExecutableSettings, plugin_env_prefix
from setup_system.sdk.types import PathAbs, PositiveFloatValue, PositiveIntValue


class Settings(ExecutableSettings):
    """Settings for this extension."""

    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("snap"))

    executable: PathAbs = Field(description="Absolute path of the local program.")

    catalog_entries: tuple[CatalogEntry, ...]
    store_timeout: PositiveFloatValue
    store_max_bytes: PositiveIntValue
    store_chunk_bytes: PositiveIntValue
    snapshot_timeout: PositiveFloatValue

    store_url: AnyHttpUrl

    @field_validator("store_url")
    @classmethod
    def validate_store(cls, url: AnyHttpUrl) -> AnyHttpUrl:
        if (
            url.scheme != "https"
            or url.username
            or url.password
            or url.query
            or url.fragment
            or not url.path
            or not url.path.endswith("/")
        ):
            from setup_system_plugin_snap.native_errors import ERROR_STORE_URL_INVALID

            from setup_system.sdk.errors import invalid

            raise invalid(ERROR_STORE_URL_INVALID)
        return url
