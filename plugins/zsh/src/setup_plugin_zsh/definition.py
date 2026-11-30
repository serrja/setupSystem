"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_zsh.actions import PluginActions
from setup_plugin_zsh.enums import PluginAction
from setup_plugin_zsh.models import Startup


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to this worker request."""
    services = PluginActions(context)
    return PluginDefinition(
        settings_model=PluginSettings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check Zsh",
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
                    label="Install Zsh",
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
                    label="Update Zsh",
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
                    label="Uninstall Zsh",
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
                    label="Configure Zsh",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    contract_version="2",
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
                    contract_version="2",
                ),
                Startup,
                services.plan_startup,
                services.verify,
            ),
        ),
        capabilities={},
    )
