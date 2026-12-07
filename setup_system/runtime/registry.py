"""Load trusted installed entry points and resolve capability selection."""

from __future__ import annotations

from importlib.metadata import EntryPoint
from typing import cast

from setup_system.infrastructure.discovery import PluginCandidate, discover_plugins
from setup_system.sdk.access import AuthorizationBackend
from setup_system.sdk.diagnostics import Redactor, present_error
from setup_system.sdk.plugins import CapabilityHandler, Plugin, PluginContext, PluginDefinition


class InstalledPlugin:
    def __init__(self, candidate: PluginCandidate) -> None:
        self.candidate = candidate
        self.error: str | None = None
        self.factory: Plugin | None = None
        self.definition: PluginDefinition | None = None
        try:
            entry = EntryPoint(candidate.plugin_id, candidate.entry_point, "setup_system.plugins")
            self.factory = cast(Plugin, entry.load())
            self.definition = self.factory(None)
        except Exception as error:
            self.error = present_error(error, Redactor()).text

    def bind(self, context: PluginContext) -> PluginDefinition:
        if self.factory is None or self.definition is None:
            raise ValueError(self.error or "Extension definition is unavailable")
        return self.factory(context)


class Registry:
    def __init__(self, selection: dict[str, str]) -> None:
        candidates = discover_plugins()
        self.installed: dict[str, InstalledPlugin] = {}
        self.selection = selection.copy()
        if candidates is not None:
            self.installed.update((item.plugin_id, InstalledPlugin(item)) for item in candidates)

    def plugin(self, plugin_id: str) -> InstalledPlugin:
        try:
            return self.installed[plugin_id]
        except KeyError as error:
            raise ValueError(f"Unknown installed extension {plugin_id}") from error

    def provider(self, capability: str, enabled: set[str]) -> tuple[str, CapabilityHandler]:
        choices = {
            key: row.definition.capabilities[capability]
            for key, row in self.installed.items()
            if row.definition is not None
            and key in enabled
            and capability in row.definition.capabilities
        }
        selected = self.selection.get(capability)
        if selected is not None:
            if selected not in choices:
                raise ValueError(f"Provider {selected} for {capability} is unavailable")
            return selected, choices[selected]
        if len(choices) != 1:
            if not choices:
                raise ValueError(f"No enabled provider for {capability}")
            raise ValueError(f"Choose a provider for {capability}: {', '.join(sorted(choices))}")
        return next(iter(choices.items()))

    def authorization(self, enabled: set[str]) -> AuthorizationBackend | None:
        choices = {
            key: row.definition.authorization
            for key, row in self.installed.items()
            if row.definition is not None
            and key in enabled
            and row.definition.authorization is not None
        }
        selected = self.selection.get("system.authorization")
        if selected is not None:
            if selected not in choices:
                raise ValueError(f"Authorization provider {selected} is unavailable")
            return choices[selected]
        if len(choices) > 1:
            raise ValueError("Choose a provider for system.authorization")
        return next(iter(choices.values()), None)
