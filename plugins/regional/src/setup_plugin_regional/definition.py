"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_regional.actions import PluginActions
from setup_plugin_regional.enums import PluginAction
from setup_plugin_regional.models import Keyboard, Locale, Timezone


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to this worker request."""
    services = PluginActions(context)
    return PluginDefinition(
        settings_model=PluginSettings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.UPDATE,
                    label="Update regional tools",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    contract_version="2",
                    target="update",
                    permissions=[Permission.ROOT],
                    description="Use the signed Debian locale and console keyboard packages.",
                    requires=(Requirement(id="system.packages", version=">=2,<3"),),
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
                    contract_version="2",
                    target="install",
                    permissions=[Permission.ROOT],
                    description="Use the signed Debian locale and console keyboard packages.",
                    requires=(Requirement(id="system.packages", version=">=2,<3"),),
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
                    contract_version="2",
                    target="timezone",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.platform", version=">=1,<2"),),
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
                    contract_version="2",
                    target="locale",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.platform", version=">=1,<2"),),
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
                    contract_version="2",
                    target="keyboard",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.platform", version=">=1,<2"),),
                ),
                Keyboard,
                services.plan,
                services.verify,
            ),
        ),
        capabilities={},
    )
