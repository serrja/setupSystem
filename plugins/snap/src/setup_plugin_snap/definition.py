"""Compose the installed handlers and their public action contracts."""

from setup_system_debian_platform.packages import ServiceAction
from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_snap.actions import PluginActions
from setup_plugin_snap.catalog import Selection
from setup_plugin_snap.enums import SnapAction


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to this worker request."""
    services = PluginActions(context)
    return PluginDefinition(
        settings_model=PluginSettings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.INSTALL,
                    label="Install snapd",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    contract_version="2",
                    target="install",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.packages", version=">=2,<3"),),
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
                    contract_version="2",
                    target="update",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.packages", version=">=2,<3"),),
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
                    contract_version="2",
                    cleanup_phase="program",
                    target="uninstall",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.packages", version=">=2,<3"),),
                    delegate="system.packages",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check Snap runtime",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                    contract_version="2",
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
                    contract_version="2",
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
                    contract_version="2",
                    target="start-system-service",
                    permissions=[Permission.ROOT],
                    description="Start the installed system snapd.service.",
                    requires=(Requirement(id="system.packages", version=">=2,<3"),),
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
                    contract_version="2",
                    target="install-apps",
                    permissions=[Permission.ROOT],
                    description="Install selected strict Store revisions.",
                    requires=(
                        Requirement(id="system.packages", version=">=2,<3"),
                        Requirement(id="system.platform", version=">=1,<2"),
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
                    contract_version="2",
                    target="update-apps",
                    permissions=[Permission.ROOT],
                    description=(
                        "Refresh selected installed applications to reviewed stable revisions."
                    ),
                    requires=(
                        Requirement(id="system.packages", version=">=2,<3"),
                        Requirement(id="system.platform", version=">=1,<2"),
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
                    contract_version="2",
                    target="remove-apps",
                    permissions=[Permission.ROOT],
                    description=(
                        "Save and verify data snapshots before removing the selected snaps."
                    ),
                    requires=(Requirement(id="system.platform", version=">=1,<2"),),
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
                    contract_version="2",
                    description="Inspect the signed installed revision of each selection.",
                    requires=(Requirement(id="system.platform", version=">=1,<2"),),
                ),
                Selection,
                services.preview_apps,
                services.observe_apps,
            ),
        ),
        capabilities={},
    )
