"""Manage Docker client contexts and the explicitly selected user service."""

from __future__ import annotations

from setup_system.sdk.configuration import PluginSettings
from setup_system.sdk.plugins import ActionServices, PluginContext, run_sync
from setup_system_plugin_docker import mode
from setup_system_plugin_docker.configuration.defaults import EXECUTABLE
from setup_system_plugin_docker.configuration.settings import Settings
from setup_system_plugin_docker.images import unused_images


class PluginActions(ActionServices):
    executable = str(EXECUTABLE)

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
            return await run_sync(mode.contexts, self.io, settings, query)
        if provider == "unused_images":
            rows = await run_sync(unused_images, self.io, settings)
            if rows is None:
                return None
            return [
                image for image in rows if image.casefold().startswith(query.casefold())
            ] or None
        raise ValueError(f"Unknown Docker choice provider {provider}")
