"""Manage Docker client contexts and the explicitly selected user service."""

from __future__ import annotations

import anyio

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.errors.choices import UnknownChoiceProviderError
from setup_system.sdk.plugins import PluginContext
from setup_system.sdk.plugins.context import require_context
from setup_system_plugin_docker import mode
from setup_system_plugin_docker.configuration.settings import Settings
from setup_system_plugin_docker.images import unused_images


class PluginActions:
    def __init__(self, context: PluginContext | None) -> None:
        self.context = context

    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str] | None:
        if not isinstance(settings, Settings):
            raise ValueError("Invalid Docker settings")
        if provider == "mode_contexts":
            return await anyio.to_thread.run_sync(
                mode.contexts, require_context(self.context).io, settings, query
            )
        if provider == "unused_images":
            rows = await anyio.to_thread.run_sync(
                unused_images, require_context(self.context).io, settings
            )
            if rows is None:
                return None
            return [
                image for image in rows if image.casefold().startswith(query.casefold())
            ] or None
        raise UnknownChoiceProviderError(provider)
