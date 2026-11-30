"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.operations.files.publication import FilePublication
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_hyprland.actions import PluginActions
from setup_plugin_hyprland.enums import PluginAction
from setup_plugin_hyprland.models import Display
from setup_plugin_hyprland.settings import Settings


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to this worker request."""
    services = PluginActions(context)
    publication = FilePublication(services.files, services.mode, True, services.holdings)
    return PluginDefinition(
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check program",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                    contract_version="2",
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
                    label="Update",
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
                    label="Uninstall",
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
                    id=LifecycleAction.CONFIGURE,
                    label="Save configuration",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    contract_version="2",
                    target="configure",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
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
                    contract_version="2",
                    target="save-monitor",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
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
                    contract_version="2",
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
