"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

from setup_plugin_chatgpt.actions import PluginActions
from setup_plugin_chatgpt.enums import PluginAction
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
from setup_system.sdk.system import PackageSelection


class Settings(PluginSettings):
    """Settings for this extension."""


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="ChatGPT",
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.INSTALL,
                    label="Install",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    target="install",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.packages"),),
                    delegate="system.packages",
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
                    step_key="packages",
                    target="update",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.packages"),),
                    delegate="system.packages",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.UNINSTALL,
                    label="Uninstall",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    cleanup_phase="program",
                    target="uninstall",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.packages"),),
                    delegate="system.packages",
                ),
                PackageSelection,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check ChatGPT",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.ACCOUNT,
                    label="Account",
                    mode=ActionMode.MANUAL,
                    step_key="account",
                    page="accounts",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.SETTINGS,
                    label="Settings",
                    mode=ActionMode.MANUAL,
                    step_key="settings",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
        ),
        capabilities={},
    )
