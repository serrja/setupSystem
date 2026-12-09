"""Present installed extensions, their form schemas and help."""

from __future__ import annotations

import asyncio
from importlib.resources import files

from setup_system.errors.catalog import ERROR_PLUGIN_LOAD_FAILED
from setup_system.runtime.configuration import Configuration
from setup_system.runtime.registry import Registry
from setup_system.sdk.application import (
    PluginInfo,
)
from setup_system.sdk.configuration import ExecutableSettings
from setup_system.sdk.errors import SetupError
from setup_system.sdk.models.field_spec import FieldSpec
from setup_system.sdk.plugins import (
    StorageScope,
    form_schema,
)


class Catalog:
    def __init__(self, registry: Registry, configuration: Configuration) -> None:
        self.registry = registry
        self.plugin_configuration = configuration

    def _plugins(self) -> tuple[PluginInfo, ...] | None:
        result = []
        for plugin_id, plugin in self.registry.installed.items():
            definition = plugin.definition
            if definition is None:
                result.append(
                    PluginInfo(
                        plugin_id=plugin_id,
                        name=plugin_id,
                        version=plugin.candidate.version,
                        enabled=False,
                        load_error=plugin.error,
                    )
                )
                continue
            config = self.plugin_configuration.view(plugin_id)
            display = config.effective.get("name")
            result.append(
                PluginInfo(
                    plugin_id=plugin_id,
                    name=display if isinstance(display, str) and display else definition.name,
                    version=plugin.candidate.version,
                    enabled=config.effective.get("enabled") is True,
                    inspect_available=definition.inspect is not None
                    or issubclass(definition.settings_model, ExecutableSettings),
                    actions=tuple(item.metadata for item in definition.registry.values()) or None,
                    load_error=config.error.text if config.error is not None else None,
                )
            )
        return (
            tuple(sorted(result, key=lambda item: (item.name.casefold(), item.plugin_id)))
            if result
            else None
        )

    async def plugins(self) -> tuple[PluginInfo, ...] | None:
        return await asyncio.to_thread(self._plugins)

    async def enabled(self) -> set[str]:
        rows = await self.plugins()
        return {row.plugin_id for row in rows if row.enabled} if rows is not None else set()

    async def help(self, plugin_id: str) -> str | None:
        plugin = self.registry.plugin(plugin_id)
        package = plugin.candidate.entry_point.split(":", 1)[0].split(".", 1)[0]

        def read() -> str | None:
            resource = files(package).joinpath("help.md")
            return resource.read_text(encoding="utf-8") if resource.is_file() else None

        return await asyncio.to_thread(read)

    async def schema(self, plugin_id: str, action_id: str) -> FieldSpec:
        plugin = self.registry.plugin(plugin_id)
        if plugin.definition is None:
            raise SetupError(ERROR_PLUGIN_LOAD_FAILED, plugin.error)
        return form_schema(plugin.definition.registry[action_id].schema, StorageScope.ACTION)
