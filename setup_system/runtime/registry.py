"""Load trusted installed entry points and resolve capability selection."""

from __future__ import annotations

from setup_system.diagnostics import Redactor, present_error
from setup_system.errors.catalog import (
    ERROR_PLUGIN_LOAD_FAILED,
    ERROR_PLUGIN_UNKNOWN,
    ERROR_PROVIDER_UNAVAILABLE,
)
from setup_system.infrastructure.discovery import load_factory
from setup_system.models.plugin_candidate import PluginCandidate
from setup_system.runtime.provider_selection import ProviderSelection
from setup_system.sdk.access import AuthorizationBackend
from setup_system.sdk.environment import PlatformFactory
from setup_system.sdk.errors import SetupError
from setup_system.sdk.plugins import CapabilityHandler, Plugin, PluginContext, PluginDefinition


class InstalledPlugin:
    def __init__(self, candidate: PluginCandidate) -> None:
        self.candidate = candidate
        self.error: str | None = None
        self.factory: Plugin | None = None
        self.definition: PluginDefinition | None = None
        try:
            self.factory, self.definition = load_factory(candidate)
        except Exception as error:
            self.error = present_error(error, Redactor()).text

    def bind(self, context: PluginContext) -> PluginDefinition:
        if self.factory is None or self.definition is None:
            raise SetupError(ERROR_PLUGIN_LOAD_FAILED, self.error)
        return self.factory(context)


class Registry:
    def __init__(
        self, selection: ProviderSelection, candidates: tuple[PluginCandidate, ...] | None
    ) -> None:
        self.installed: dict[str, InstalledPlugin] = {}
        self.selection = selection
        if candidates is not None:
            self.installed.update((item.plugin_id, InstalledPlugin(item)) for item in candidates)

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

    def platform(self) -> PlatformFactory | None:
        choices = {
            key: row.definition.platform
            for key, row in self.installed.items()
            if row.definition is not None and row.definition.platform is not None
        }
        binding = self.selection.choose("system.context", choices)
        return binding[1] if binding is not None else None

    def authorization(self, enabled: set[str]) -> AuthorizationBackend | None:
        choices = {
            key: row.definition.authorization
            for key, row in self.installed.items()
            if row.definition is not None
            and key in enabled
            and row.definition.authorization is not None
        }
        binding = self.selection.choose("system.authorization", choices)
        return binding[1] if binding is not None else None
