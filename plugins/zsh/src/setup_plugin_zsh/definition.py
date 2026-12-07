"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

from setup_plugin_zsh.actions import PluginActions
from setup_plugin_zsh.enums import PluginAction
from setup_plugin_zsh.models import Startup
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
        name="Zsh",
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check Zsh",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.INSTALL,
                    label="Install Zsh",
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
                    label="Update Zsh",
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
                    label="Uninstall Zsh",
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
                    id=LifecycleAction.CONFIGURE,
                    label="Configure Zsh",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    target="configure",
                    permissions=[Permission.USER_FILES],
                ),
                Inputs,
                services.plan_configuration,
                services.observe_configuration,
                executor=services.execute_configuration,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.VERIFY_STARTUP,
                    label="Verify Zsh startup modes",
                    mode=ActionMode.READ_ONLY,
                    step_key="verify-startup",
                ),
                Startup,
                services.plan_startup,
                services.verify,
            ),
        ),
        capabilities={},
    )
