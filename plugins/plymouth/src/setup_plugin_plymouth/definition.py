"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_plymouth.actions import PluginActions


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
                    label="Check",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                    contract_version="2",
                    requires=(Requirement(id="system.platform", version=">=1,<2"),),
                ),
                Inputs,
                services.plan,
                services.verify,
                step_readback=services.readback,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.INSTALL,
                    label="Install",
                    mode=ActionMode.MUTATION,
                    step_key="install",
                    contract_version="2",
                    target="install",
                    permissions=[Permission.ROOT],
                    requires=(
                        Requirement(id="system.packages", version=">=2,<3"),
                        Requirement(id="system.platform", version=">=1,<2"),
                    ),
                ),
                Inputs,
                services.plan,
                services.verify,
                step_readback=services.readback,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.UPDATE,
                    label="Update",
                    mode=ActionMode.MUTATION,
                    step_key="update",
                    contract_version="2",
                    target="update",
                    permissions=[Permission.ROOT],
                    requires=(
                        Requirement(id="system.packages", version=">=2,<3"),
                        Requirement(id="system.platform", version=">=1,<2"),
                    ),
                ),
                Inputs,
                services.plan,
                services.verify,
                step_readback=services.readback,
            ),
            ActionDefinition(
                Action(
                    id=LifecycleAction.CONFIGURE,
                    label="Configure",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    contract_version="2",
                    target="configure",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.platform", version=">=1,<2"),),
                ),
                Inputs,
                services.plan,
                services.verify,
                step_readback=services.readback,
            ),
        ),
        capabilities={},
    )
