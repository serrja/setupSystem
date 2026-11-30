"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.runtime.bindings import local_action
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_gh import actions as handlers
from setup_plugin_gh.actions import Account, PluginActions, SignIn
from setup_plugin_gh.enums import AccountAction
from setup_plugin_gh.models import Settings


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to this worker request."""
    services = PluginActions(context)
    return PluginDefinition(
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check Git",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                    contract_version="2",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            local_action(
                Action(
                    id=AccountAction.STATUS,
                    label="Account status",
                    mode=ActionMode.READ_ONLY,
                    step_key="status",
                    contract_version="2",
                    page="accounts",
                    permissions=[Permission.ACCOUNT_STATUS],
                ),
                Settings,
                Account,
                handlers.status_plan,
            ),
            local_action(
                Action(
                    id=AccountAction.LOGIN,
                    label="Sign in",
                    mode=ActionMode.MUTATION,
                    step_key="login",
                    contract_version="2",
                    page="accounts",
                    target="login",
                    permissions=[Permission.ACCOUNT_STATUS, Permission.NATIVE_TERMINAL],
                    description=(
                        "Open the official client in a separate terminal and verify the "
                        "selected sign-in."
                    ),
                ),
                Settings,
                SignIn,
                handlers.login_plan,
                handlers.verify_login,
                handlers.login,
            ),
            local_action(
                Action(
                    id=AccountAction.LOGOUT,
                    label="Sign out",
                    mode=ActionMode.MUTATION,
                    step_key="logout",
                    contract_version="2",
                    page="accounts",
                    target="logout",
                    permissions=[Permission.ACCOUNT_STATUS],
                ),
                Settings,
                Account,
                handlers.logout_plan,
                handlers.verify_logout,
                handlers.logout,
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
        ),
        capabilities={},
    )
