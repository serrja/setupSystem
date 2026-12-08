"""Stable identity and a real BaseSettings prefix, without dynamic host registries."""

from __future__ import annotations

from collections.abc import Mapping
from contextvars import ContextVar
from typing import Self

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    DotEnvSettingsSource,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from setup_system.sdk._validation import Values
from setup_system.sdk.configuration import defaults
from setup_system.sdk.configuration.plugin_identity import plugin_env_prefix
from setup_system.sdk.types import PathAbs, PositiveFloatValue

_saved: ContextVar[Mapping[str, object] | None] = ContextVar("saved_plugin_settings", default=None)
_sources: ContextVar[tuple[str, PathAbs | None] | None] = ContextVar(
    "plugin_settings_sources", default=None
)
_environment_fields: ContextVar[set[str] | None] = ContextVar(
    "plugin_environment_fields", default=None
)


class PluginSettings(BaseSettings):
    """Settings shared by extensions. Display names have no effect on plugin identity."""

    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        dotenv_filtering="only_existing",
        extra="forbid",
        hide_input_in_errors=True,
        frozen=True,
    )

    name: str = Field(default=defaults.PLUGIN_NAME, description="Display name of the extension.")
    enabled: bool = Field(
        default=defaults.PLUGIN_ENABLED, description="Make this extension available."
    )
    timeout_seconds: PositiveFloatValue = Field(
        default=defaults.PLUGIN_TIMEOUT_SECONDS, description="Default command timeout in seconds."
    )

    @classmethod
    def resolve(
        cls,
        plugin_id: str,
        *,
        name: str,
        saved: Values,
        dotenv: PathAbs | None = None,
        overrides: Values | None = None,
    ) -> tuple[Self, frozenset[str]]:
        environment_fields: set[str] = set()
        saved_token = _saved.set({"name": name, **saved})
        environment_token = _environment_fields.set(environment_fields)
        sources_token = _sources.set((plugin_env_prefix(plugin_id), dotenv))
        try:
            settings = cls.model_validate({} if overrides is None else overrides)
        finally:
            _sources.reset(sources_token)
            _environment_fields.reset(environment_token)
            _saved.reset(saved_token)
        return settings, frozenset(environment_fields)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        saved = _saved.get()

        class SavedSettings(PydanticBaseSettingsSource):
            def get_field_value(self, field: object, field_name: str) -> tuple[object, str, bool]:
                return (saved.get(field_name) if saved is not None else None, field_name, False)

            def __call__(self) -> dict[str, object]:
                return {} if saved is None else dict(saved)

        class TrackedSource(PydanticBaseSettingsSource):
            def __init__(self, source: PydanticBaseSettingsSource) -> None:
                super().__init__(settings_cls)
                self.source = source

            def get_field_value(self, field: object, field_name: str) -> tuple[object, str, bool]:
                raise RuntimeError("The underlying source builds the complete mapping")

            def __call__(self) -> dict[str, object]:
                values: dict[str, object] = self.source()
                fields = _environment_fields.get()
                if fields is not None:
                    fields.update(values)
                return values

        sources = _sources.get()
        if saved is None or sources is None:
            return (init_settings,)
        prefix, dotenv = sources
        return (
            init_settings,
            TrackedSource(EnvSettingsSource(settings_cls, env_prefix=prefix)),
            TrackedSource(DotEnvSettingsSource(settings_cls, env_prefix=prefix, env_file=dotenv)),
            SavedSettings(settings_cls),
        )
