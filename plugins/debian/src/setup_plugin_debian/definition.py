"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import CapabilityHandler, PluginDefinition

from setup_plugin_debian.actions import PluginActions
from setup_plugin_debian.adapters.recovery import RecoveryProvider
from setup_plugin_debian.cleanup_provider import CleanupProvider
from setup_plugin_debian.platform_provider import PlatformProvider
from setup_plugin_debian.providers import PackageProvider


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to this worker request."""
    services = PluginActions(context)
    return PluginDefinition(
        settings_model=PluginSettings,
        services=services,
        actions=(),
        capabilities={
            "system.package-cleanup": CapabilityHandler(
                "2", CleanupProvider(), frozenset({Permission.ROOT, Permission.REMOVE_PREEXISTING})
            ),
            "system.packages": CapabilityHandler(
                "2", PackageProvider(), frozenset({Permission.ROOT})
            ),
            "system.platform": CapabilityHandler("1", PlatformProvider()),
            "operation.recovery": CapabilityHandler("2", RecoveryProvider()),
        },
    )
