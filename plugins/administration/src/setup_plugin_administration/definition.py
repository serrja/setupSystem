"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_administration.actions import PluginActions
from setup_plugin_administration.enums import PluginAction
from setup_plugin_administration.models import Login


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to this worker request."""
    services = PluginActions(context)
    return PluginDefinition(
        settings_model=PluginSettings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=PluginAction.GRANT_SUDO,
                    label="Grant sudo access",
                    mode=ActionMode.MUTATION,
                    step_key="grant-sudo",
                    contract_version="2",
                    target="grant-sudo",
                    permissions=[Permission.ROOT, Permission.SU],
                    requires=(Requirement(id="system.platform", version=">=1,<2"),),
                ),
                Login,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.VERIFY_SUDO,
                    label="Verify effective access",
                    mode=ActionMode.AUTHENTICATED_CHECK,
                    step_key="verify-sudo",
                    contract_version="2",
                    target="verify-sudo",
                    permissions=[Permission.ROOT, Permission.SU],
                    description=(
                        "Authenticate and verify the selected account\u2019s "
                        "effective Debian sudo policy."
                    ),
                    requires=(Requirement(id="system.platform", version=">=1,<2"),),
                ),
                Login,
                services.plan,
                services.verify,
            ),
        ),
        capabilities={},
    )
