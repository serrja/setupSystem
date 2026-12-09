"""Index trusted registrations and look up their declared capabilities."""

from __future__ import annotations

from collections.abc import Iterable

from setup_system.errors.catalog import (
    ERROR_PLUGIN_LOAD_FAILED,
    ERROR_PLUGIN_UNKNOWN,
    ERROR_PROVIDER_UNAVAILABLE,
)
from setup_system.models.plugin_candidate import PluginCandidate
from setup_system.runtime.provider_selection import ProviderSelection
from setup_system.sdk.access import AuthorizationBackend
from setup_system.sdk.environment import PlatformFactory
from setup_system.sdk.errors import SetupError
from setup_system.sdk.plugins import CapabilityHandler, Plugin, PluginContext, PluginDefinition


class InstalledPlugin:
    def __init__(
        self,
        candidate: PluginCandidate,
        factory: Plugin | None = None,
        definition: PluginDefinition | None = None,
        *,
        error: str | None = None,
    ) -> None:
        self.candidate = candidate
        self.error = error
        self.factory = factory
        self.definition = definition

    def bind(self, context: PluginContext) -> PluginDefinition:
        if self.factory is None or self.definition is None:
            raise SetupError(ERROR_PLUGIN_LOAD_FAILED, self.error)
        return self.factory(context)


class Registry:
    def __init__(self, selection: ProviderSelection, plugins: Iterable[InstalledPlugin]) -> None:
        self.installed = {plugin.candidate.plugin_id: plugin for plugin in plugins}
        self.selection = selection

    def plugin(self, plugin_id: str) -> InstalledPlugin:
        try:
            return self.installed[plugin_id]
        except KeyError as error:
            raise SetupError(ERROR_PLUGIN_UNKNOWN, plugin_id) from error

    def provider(self, capability: str, enabled: set[str]) -> tuple[str, CapabilityHandler]:
        choices = {
            key: row.definition.capabilities[capability]
            for key, row in self.installed.items()
            if row.definition is not None
            and key in enabled
            and capability in row.definition.capabilities
        }
        binding = self.selection.choose(capability, choices)
        if binding is None:
            raise SetupError(ERROR_PROVIDER_UNAVAILABLE, capability)
        return binding

    def platform(self, enabled: set[str]) -> PlatformFactory | None:
        choices = {
            key: row.definition.platform
            for key, row in self.installed.items()
            if key in enabled and row.definition is not None and row.definition.platform is not None
        }
        binding = self.selection.choose("system.context", choices)
        return binding[1] if binding is not None else None

    def authorization(self, enabled: set[str]) -> tuple[str, AuthorizationBackend] | None:
        choices = {
            key: row.definition.authorization
            for key, row in self.installed.items()
            if row.definition is not None
            and key in enabled
            and row.definition.authorization is not None
        }
        binding = self.selection.choose("system.authorization", choices)
        return binding
