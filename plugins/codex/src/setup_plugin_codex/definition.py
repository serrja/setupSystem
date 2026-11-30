"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action
from setup_system_sdk.runtime.bindings import local_action
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import PluginDefinition

from setup_plugin_codex import account, artifacts, configuration
from setup_plugin_codex import actions as handlers
from setup_plugin_codex.actions import PluginActions
from setup_plugin_codex.enums import ClientAction
from setup_plugin_codex.models import McpServer, Project, Settings, SignIn


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to this worker request."""
    services = PluginActions(context)
    return PluginDefinition(
        settings_model=Settings,
        services=services,
        actions=(
            local_action(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check Codex",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                    contract_version="2",
                ),
                Settings,
                Inputs,
                account.check,
            ),
            local_action(
                Action(
                    id=LifecycleAction.INSTALL,
                    label="Install official CLI",
                    mode=ActionMode.MUTATION,
                    step_key="install",
                    contract_version="2",
                    target="install",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
                ),
                Settings,
                Inputs,
                artifacts.install_plan,
                artifacts.verify,
                artifacts.install,
            ),
            local_action(
                Action(
                    id=LifecycleAction.UPDATE,
                    label="Update official CLI",
                    mode=ActionMode.MUTATION,
                    step_key="update",
                    contract_version="2",
                    target="update",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
                ),
                Settings,
                Inputs,
                artifacts.install_plan,
                artifacts.verify,
                artifacts.install,
            ),
            local_action(
                Action(
                    id=LifecycleAction.CONFIGURE,
                    label="Configure client",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    contract_version="2",
                    target="configure",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
                ),
                Settings,
                Project,
                configuration.project_plan,
                configuration.project.verify,
                configuration.project.execute,
            ),
            local_action(
                Action(
                    id=ClientAction.LOGIN,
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
                account.login_plan,
                account.verify_login,
                account.login,
            ),
            local_action(
                Action(
                    id=ClientAction.STATUS,
                    label="Account status",
                    mode=ActionMode.READ_ONLY,
                    step_key="status",
                    contract_version="2",
                    page="accounts",
                    permissions=[Permission.ACCOUNT_STATUS],
                ),
                Settings,
                Inputs,
                account.status_plan,
            ),
            local_action(
                Action(
                    id=ClientAction.LOGOUT,
                    label="Sign out",
                    mode=ActionMode.MUTATION,
                    step_key="logout",
                    contract_version="2",
                    page="accounts",
                    target="logout",
                    permissions=[Permission.ACCOUNT_STATUS],
                ),
                Settings,
                Inputs,
                account.logout_plan,
                account.verify_logout,
                account.logout,
            ),
            local_action(
                Action(
                    id=ClientAction.MCP,
                    label="Manage MCP servers",
                    mode=ActionMode.MANUAL,
                    step_key="mcp",
                    contract_version="2",
                ),
                Settings,
                Inputs,
                handlers.mcp,
            ),
            local_action(
                Action(
                    id=ClientAction.SKILLS,
                    label="Manage skills",
                    mode=ActionMode.MANUAL,
                    step_key="skills",
                    contract_version="2",
                ),
                Settings,
                Inputs,
                handlers.skills,
            ),
            local_action(
                Action(
                    id=LifecycleAction.UNINSTALL,
                    label="Uninstall managed CLI",
                    mode=ActionMode.MUTATION,
                    step_key="uninstall",
                    contract_version="2",
                    cleanup_phase="program",
                    target="uninstall",
                    permissions=[Permission.USER_FILES],
                ),
                Settings,
                Inputs,
                artifacts.removal_plan,
                artifacts.verify,
                artifacts.remove,
            ),
            local_action(
                Action(
                    id=ClientAction.CONFIGURE_MCP,
                    label="Register a reviewed HTTPS MCP server",
                    mode=ActionMode.MUTATION,
                    step_key="configure-mcp",
                    contract_version="2",
                    target="configure-mcp",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
                ),
                Settings,
                McpServer,
                configuration.mcp_plan,
                configuration.mcp.verify,
                configuration.mcp.execute,
            ),
        ),
        capabilities={},
    )
