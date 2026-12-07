"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

from setup_plugin_plymouth.actions import PluginActions
from setup_system.sdk.access import Permission
from setup_system.sdk.plugins import (
    Action,
    ActionDefinition,
    ActionMode,
    Inputs,
    LifecycleAction,
    PluginContext,
    PluginDefinition,
    Requirement,
)
from setup_system.sdk.settings import PluginSettings


class Settings(PluginSettings):
    """Settings for this extension."""


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="Plymouth",
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                    requires=(Requirement(id="system.platform"),),
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.INSTALL,
                    label="Install",
                    mode=ActionMode.MUTATION,
                    step_key="install",
                    target="install",
                    permissions=[Permission.ROOT],
                    requires=(
                        Requirement(id="system.packages"),
                        Requirement(id="system.platform"),
                    ),
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.UPDATE,
                    label="Update",
                    mode=ActionMode.MUTATION,
                    step_key="update",
                    target="update",
                    permissions=[Permission.ROOT],
                    requires=(
                        Requirement(id="system.packages"),
                        Requirement(id="system.platform"),
                    ),
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.CONFIGURE,
                    label="Configure",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    target="configure",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.platform"),),
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
        ),
        capabilities={},
    )
