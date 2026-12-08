"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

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
    local_action,
)
from setup_system.sdk.system import PackageSelection
from setup_system_plugin_gh import actions as handlers
from setup_system_plugin_gh.actions import Account, PluginActions, SignIn
from setup_system_plugin_gh.configuration.settings import Settings
from setup_system_plugin_gh.enums import AccountAction


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="GitHub CLI",
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check Git",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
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
                    label="Update",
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
                    label="Uninstall",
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
        ),
        capabilities={},
    )
