"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

from setup_system.sdk.access import Permission
from setup_system.sdk.plugins import (
    Action,
    ActionMode,
    Inputs,
    LifecycleAction,
    PluginContext,
    PluginDefinition,
    local_action,
)
from setup_system_plugin_codex import account, artifacts
from setup_system_plugin_codex import actions as handlers
from setup_system_plugin_codex import program_configuration as configuration
from setup_system_plugin_codex.actions import PluginActions
from setup_system_plugin_codex.configuration.settings import Settings
from setup_system_plugin_codex.enums import ClientAction
from setup_system_plugin_codex.models import McpServer, Project, SignIn


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="Codex CLI",
        settings_model=Settings,
        services=services,
        actions=(
            local_action(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check Codex",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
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
                    target="install",
                    permissions=[Permission.USER_FILES],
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
                    target="update",
                    permissions=[Permission.USER_FILES],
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
                    target="configure",
                    permissions=[Permission.USER_FILES],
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
                    target="configure-mcp",
                    permissions=[Permission.USER_FILES],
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
