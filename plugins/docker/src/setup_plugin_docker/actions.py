"""Manage Docker client contexts and the explicitly selected user service."""

from __future__ import annotations

from importlib.resources import files as package_files
from pathlib import Path

from setup_plugin_docker import mode
from setup_plugin_docker.images import unused_images
from setup_plugin_docker.models import Settings
from setup_system.sdk.plugins import ActionServices, PluginContext, run_sync
from setup_system.sdk.settings import PluginSettings


class PluginActions(ActionServices):
    executable = "/usr/bin/docker"
    package_folder = Path(str(package_files("setup_plugin_docker").joinpath("resources")))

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
