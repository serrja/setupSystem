"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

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
from setup_system_plugin_regional.actions import PluginActions
from setup_system_plugin_regional.configuration.settings import Settings as Settings
from setup_system_plugin_regional.enums import PluginAction
from setup_system_plugin_regional.models import Keyboard, Locale, Timezone


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="Regional settings",
        settings_model=Settings,
        choices=services.choices,
        inspect=services.inspect,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.UPDATE,
                    label="Update regional tools",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    target="update",
                    permissions=[Permission.ROOT],
                    description="Use the signed Debian locale and console keyboard packages.",
                    requires=(Requirement(id="system.packages"),),
                    delegate="system.packages",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.INSTALL,
                    label="Install regional tools",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    target="install",
                    permissions=[Permission.ROOT],
                    description="Use the signed Debian locale and console keyboard packages.",
                    requires=(Requirement(id="system.packages"),),
                    delegate="system.packages",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.TIMEZONE,
                    label="Set timezone",
                    mode=ActionMode.MUTATION,
                    step_key="timezone",
                    target="timezone",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.platform"),),
                ),
                Timezone,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.LOCALE,
                    label="Set locale",
                    mode=ActionMode.MUTATION,
                    step_key="locale",
                    target="locale",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.platform"),),
                ),
                Locale,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.KEYBOARD,
                    label="Set keyboard",
                    mode=ActionMode.MUTATION,
                    step_key="keyboard",
                    target="keyboard",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.platform"),),
                ),
                Keyboard,
                services.plan,
                services.verify,
            ),
        ),
        capabilities={},
    )
