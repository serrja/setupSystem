"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

from setup_system_toolchain.tools import ToolAction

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
from setup_system.sdk.system import PackageSelection
from setup_system_plugin_python.actions import PluginActions
from setup_system_plugin_python.configuration.settings import Settings


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="Python tools",
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check tool availability",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                ),
                Inputs,
                services.plan_status,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.INSTALL,
                    label="Install Debian prerequisites",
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
                    label="Update Debian prerequisites",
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
                    id=LifecycleAction.CONFIGURE,
                    label="Configure user tools",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    target="configure",
                    permissions=[Permission.USER_FILES],
                ),
                Inputs,
                services.plan_tools,
                services.observe_tools,
                executor=services.build_tools,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.UNINSTALL,
                    label="Remove selected Debian packages",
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
                    id=ToolAction.REMOVE,
                    label="Remove user tools",
                    mode=ActionMode.MUTATION,
                    step_key="remove-tools",
                    cleanup_phase="local",
                    target="remove-tools",
                    permissions=[Permission.USER_FILES],
                ),
                Inputs,
                services.plan_removal,
                services.observe_removal,
                executor=services.execute_removal,
            ),
        ),
        capabilities={},
    )
