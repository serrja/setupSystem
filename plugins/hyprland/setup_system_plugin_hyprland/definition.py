"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

from setup_system_plugin_linux.files.publication import FilePublication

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
from setup_system_plugin_hyprland.actions import PluginActions
from setup_system_plugin_hyprland.configuration.settings import Settings
from setup_system_plugin_hyprland.enums import PluginAction
from setup_system_plugin_hyprland.models import Display


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    publication = FilePublication(services.files, services.mode, True)
    return PluginDefinition(
        name="Hyprland",
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check program",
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
                    id=LifecycleAction.CONFIGURE,
                    label="Save configuration",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    target="configure",
                    permissions=[Permission.USER_FILES],
                ),
                Inputs,
                publication.plan,
                publication.verify,
                executor=publication.execute,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.SAVE_MONITOR,
                    label="Save monitor layout",
                    mode=ActionMode.MUTATION,
                    step_key="save-monitor",
                    target="save-monitor",
                    permissions=[Permission.USER_FILES],
                ),
                Display,
                publication.plan,
                publication.verify,
                executor=publication.execute,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.TEST_MONITOR,
                    label="Test monitor temporarily",
                    mode=ActionMode.MUTATION,
                    step_key="test-monitor",
                    target="test-monitor",
                    permissions=[Permission.SESSION_OUTPUT],
                    description="Restore the original output after twelve seconds.",
                ),
                Display,
                services.plan_monitor_test,
                services.observe_monitor,
                executor=services.execute_monitor_test,
            ),
        ),
        capabilities={},
    )
