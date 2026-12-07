"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

from setup_plugin_debian.actions import PluginActions
from setup_plugin_debian.cleanup_provider import CleanupProvider
from setup_plugin_debian.platform_provider import PlatformProvider
from setup_plugin_debian.providers import PackageProvider
from setup_system.sdk.access import Permission
from setup_system.sdk.plugins import CapabilityHandler, PluginContext, PluginDefinition
from setup_system.sdk.settings import PluginSettings


class Settings(PluginSettings):
    """Settings for this extension."""


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="Debian",
        settings_model=Settings,
        services=services,
        actions=(),
        capabilities={
            "system.package-cleanup": CapabilityHandler(
                CleanupProvider(), frozenset({Permission.ROOT, Permission.REMOVE_PREEXISTING})
            ),
            "system.packages": CapabilityHandler(PackageProvider(), frozenset({Permission.ROOT})),
            "system.platform": CapabilityHandler(PlatformProvider()),
        },
    )
