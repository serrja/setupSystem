"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

from setup_system_debian_platform.packages import ServiceAction

from setup_plugin_snap.actions import PluginActions
from setup_plugin_snap.catalog import Selection
from setup_plugin_snap.enums import SnapAction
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
        name="Snap",
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.INSTALL,
                    label="Install snapd",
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
                    label="Update snapd",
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
                    label="Remove snapd",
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
                    label="Check Snap runtime",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                ),
                Inputs,
                services.plan,
                services.observe_inventory,
            ),
            ActionDefinition(
                Action(
                    id=SnapAction.LIST_INSTALLED,
                    label="List installed revisions",
                    mode=ActionMode.READ_ONLY,
                    step_key="list-installed",
                    description="Read all installed revisions from the local snapd daemon.",
                ),
                Inputs,
                services.plan,
                services.observe_inventory,
            ),
            ActionDefinition(
                Action(
                    id=ServiceAction.START,
                    label="Start Snap service",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    target="start-system-service",
                    permissions=[Permission.ROOT],
                    description="Start the installed system snapd.service.",
                    requires=(Requirement(id="system.packages"),),
                    delegate="system.packages",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=SnapAction.INSTALL_APPS,
                    label="Install applications",
                    mode=ActionMode.MUTATION,
                    step_key="install-apps",
                    target="install-apps",
                    permissions=[Permission.ROOT],
                    description="Install selected strict Store revisions.",
                    requires=(
                        Requirement(id="system.packages"),
                        Requirement(id="system.platform"),
                    ),
                ),
                Selection,
                services.preview_apps,
                services.observe_apps,
            ),
            ActionDefinition(
                Action(
                    id=SnapAction.UPDATE_APPS,
                    label="Update applications",
                    mode=ActionMode.MUTATION,
                    step_key="update-apps",
                    target="update-apps",
                    permissions=[Permission.ROOT],
                    description=(
                        "Refresh selected installed applications to reviewed stable revisions."
                    ),
                    requires=(
                        Requirement(id="system.packages"),
                        Requirement(id="system.platform"),
                    ),
                ),
                Selection,
                services.preview_apps,
                services.observe_apps,
            ),
            ActionDefinition(
                Action(
                    id=SnapAction.REMOVE_APPS,
                    label="Remove applications",
                    mode=ActionMode.MUTATION,
                    step_key="remove-apps",
                    target="remove-apps",
                    permissions=[Permission.ROOT],
                    description=(
                        "Save and verify data snapshots before removing the selected snaps."
                    ),
                    requires=(Requirement(id="system.platform"),),
                ),
                Selection,
                services.preview_apps,
                services.observe_apps,
            ),
            ActionDefinition(
                Action(
                    id=SnapAction.CHECK_APPS,
                    label="Check applications",
                    mode=ActionMode.READ_ONLY,
                    step_key="check-apps",
                    description="Inspect the signed installed revision of each selection.",
                    requires=(Requirement(id="system.platform"),),
                ),
                Selection,
                services.preview_apps,
                services.observe_apps,
            ),
        ),
        capabilities={},
    )
