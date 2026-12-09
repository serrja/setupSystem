"""Load effective settings and apply revision-checked dotenv edits."""

from __future__ import annotations

import asyncio

from setup_system.diagnostics import Redactor, present_error, secret_values
from setup_system.errors.catalog import ERROR_DOTENV_CONFLICT, ERROR_PLUGIN_LOAD_FAILED
from setup_system.infrastructure.settings import (
    SettingsStore,
    dotenv_fields,
    dotenv_update,
    editable_settings,
    effective_settings,
)
from setup_system.runtime.registry import InstalledPlugin, Registry
from setup_system.sdk.application import PluginConfiguration
from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.enums.setting_source import SettingSource
from setup_system.sdk.errors import SetupError
from setup_system.sdk.plugins import StorageScope, Values, form_schema


def _model(plugin: InstalledPlugin) -> type[PluginSettings]:
    if plugin.definition is None:
        raise SetupError(ERROR_PLUGIN_LOAD_FAILED, plugin.error)
    return plugin.definition.settings_model


class Configuration:
    def __init__(self, store: SettingsStore, registry: Registry) -> None:
        self.store = store
        self.registry = registry

    def resolve(self, plugin: InstalledPlugin, overrides: Values | None = None) -> PluginSettings:
        model = _model(plugin)
        document, _ = self.store.load()
        config, _ = effective_settings(model, dotenv_fields(model, document), overrides)
        return config

    def view(self, plugin_id: str) -> PluginConfiguration:
        model = _model(self.registry.plugin(plugin_id))
        fields = form_schema(model, StorageScope.SETTINGS)
        saved: Values = {}
        revision = None
        try:
            document, revision = self.store.load()
            raw = dotenv_fields(model, document)
            saved = editable_settings(model, raw)
            config, environment = effective_settings(model, raw)
            return PluginConfiguration(
                schema_fields=fields,
                saved=saved,
                effective=config.model_dump(mode="json"),
                environment=environment,
                sources={
                    key: SettingSource.ENVIRONMENT if key in environment else SettingSource.DOTENV
                    for key in environment | saved.keys()
                },
                revision=revision if self.store.path is not None else None,
            )
        except Exception as error:
            return PluginConfiguration(
                schema_fields=fields,
                saved=saved,
                effective={},
                environment=frozenset(),
                revision=revision if self.store.path is not None else None,
                error=present_error(error, Redactor(secret_values(saved))),
            )

    async def load(self, plugin_id: str) -> PluginConfiguration:
        return await asyncio.to_thread(self.view, plugin_id)

    def save(self, plugin_id: str, values: Values | None, revision: str) -> PluginConfiguration:
        model = _model(self.registry.plugin(plugin_id))
        document, current_revision = self.store.load()
        if current_revision != revision:
            raise SetupError(ERROR_DOTENV_CONFLICT)
        if values is not None:
            effective_settings(model, values, values)
        remove, update = dotenv_update(model, document, values)
        self.store.save(remove, update, revision)
        return self.view(plugin_id)
