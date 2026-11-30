"""Manage Docker client contexts and the explicitly selected user service."""

from importlib.resources import files as package_files
from pathlib import Path

from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.services import ActionServices

from setup_plugin_docker import mode
from setup_plugin_docker.images import unused_images
from setup_plugin_docker.models import Settings


class PluginActions(ActionServices):
    executable = "/usr/bin/docker"
    package_folder = Path(str(package_files("setup_plugin_docker").joinpath("resources")))

    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str]:
        if provider == "mode_contexts" and isinstance(settings, Settings):
            return await run_sync(mode.contexts, self.io, settings, query)
        if provider == "unused_images" and isinstance(settings, Settings):
            return [
                i for i in await run_sync(unused_images, self.io, settings) if i.startswith(query)
            ][:50]
        return []
