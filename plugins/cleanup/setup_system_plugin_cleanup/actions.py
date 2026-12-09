"""Present the reviewed package cleanup catalog through the selected provider."""

from __future__ import annotations

from pydantic import TypeAdapter

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.errors.choices import UnknownChoiceProviderError
from setup_system.sdk.plugins import PluginContext, Result
from setup_system.sdk.system import CapabilityRequest
from setup_system_plugin_cleanup.configuration.settings import Settings


class PluginActions:
    async def inspect(
        self, settings: PluginSettings, context: PluginContext | None = None
    ) -> Result:
        if context is None:
            raise ValueError("A package cleanup provider is required")
        return Result.model_validate(
            (
                await context.inspect_provider(
                    CapabilityRequest(
                        capability="system.package-cleanup",
                        step_key="packages",
                        payload={"consumer": "cleanup", "action": "inspect", "inputs": {}},
                    )
                )
            )["result"]
        )

    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str] | None:
        """Return the matching page, or None when the catalog has no matches."""
        if provider != "candidates":
            raise UnknownChoiceProviderError(provider)
        if context is None:
            raise ValueError("A package cleanup provider is required")
        result = await context.inspect_provider(
            CapabilityRequest(
                capability="system.package-cleanup",
                step_key="packages",
                payload={"consumer": "cleanup", "action": "choices", "inputs": {}},
            )
        )
        rows = TypeAdapter(list[str]).validate_python(result["choices"])
        limit = Settings.model_validate(settings.model_dump()).choice_limit
        found = [name for name in sorted(rows) if query.casefold() in name.casefold()]
        return found[:limit] if found else None
