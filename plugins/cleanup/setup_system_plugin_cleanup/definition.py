"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

from setup_system.sdk.access import Permission
from setup_system.sdk.plugins import (
    Action,
    ActionDefinition,
    ActionMode,
    PluginContext,
    PluginDefinition,
    Requirement,
)
from setup_system_plugin_cleanup.actions import PluginActions
from setup_system_plugin_cleanup.configuration.settings import Settings
from setup_system_plugin_cleanup.enums import Mode
from setup_system_plugin_cleanup.models import Candidates, PurgeCandidates


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="Cleanup",
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=Mode.REMOVE,
                    label="Remove",
                    mode=ActionMode.MUTATION,
                    step_key="cleanup",
                    target="remove",
                    permissions=[Permission.ROOT, Permission.REMOVE_PREEXISTING],
                    requires=(Requirement(id="system.package-cleanup"),),
                    delegate="system.package-cleanup",
                ),
                Candidates,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=Mode.PURGE,
                    label="Purge",
                    mode=ActionMode.MUTATION,
                    step_key="cleanup",
                    target="purge",
                    permissions=[Permission.ROOT, Permission.REMOVE_PREEXISTING],
                    requires=(Requirement(id="system.package-cleanup"),),
                    delegate="system.package-cleanup",
                ),
                PurgeCandidates,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=Mode.AUTOREMOVE,
                    label="Autoremove",
                    mode=ActionMode.MUTATION,
                    step_key="cleanup",
                    target="autoremove",
                    permissions=[Permission.ROOT, Permission.REMOVE_PREEXISTING],
                    requires=(Requirement(id="system.package-cleanup"),),
                    delegate="system.package-cleanup",
                ),
                Candidates,
                services.plan,
                services.verify,
            ),
        ),
        capabilities={},
    )
