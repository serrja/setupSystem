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
from setup_system_plugin_docker import authentication, contexts, daemon, images
from setup_system_plugin_docker import services as systemd
from setup_system_plugin_docker.actions import PluginActions
from setup_system_plugin_docker.configuration.settings import Settings
from setup_system_plugin_docker.enums import DockerAction
from setup_system_plugin_docker.mode import DaemonMode
from setup_system_plugin_docker.models import Context, Image
from setup_system_plugin_docker.program_configuration import Daemon, RemoveContexts
from setup_system_plugin_docker.registry import Registry, SignIn


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="Docker",
        settings_model=Settings,
        services=services,
        actions=(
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
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check Docker",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
                ),
                Inputs,
                services.plan,
                services.verify,
            ),
            local_action(
                Action(
                    id=DockerAction.SETUP_MODE,
                    label="Select local daemon context",
                    mode=ActionMode.MUTATION,
                    step_key="setup-mode",
                    target="setup-mode",
                    permissions=[Permission.CLIENT_CONTEXT, Permission.USER_FILES],
                    description=(
                        "Select the reviewed local Docker daemon context for the current user."
                    ),
                ),
                Settings,
                DaemonMode,
                daemon.mode_plan,
                daemon.verify_selection,
                daemon.select,
            ),
            local_action(
                Action(
                    id=DockerAction.CREATE_CONTEXT,
                    label="Create context",
                    mode=ActionMode.MUTATION,
                    step_key="create-context",
                    target="create-context",
                    permissions=[Permission.CLIENT_CONTEXT],
                ),
                Settings,
                Context,
                contexts.create_plan,
                contexts.verify_created,
                contexts.create,
            ),
            local_action(
                Action(
                    id=DockerAction.START_SERVICE,
                    label="Start service",
                    mode=ActionMode.MUTATION,
                    step_key="start-service",
                    target="start-service",
                    permissions=[Permission.USER_SERVICE],
                ),
                Settings,
                Inputs,
                systemd.user_plan,
                systemd.verify_user,
                systemd.transition,
            ),
            local_action(
                Action(
                    id=DockerAction.STOP_SERVICE,
                    label="Stop service",
                    mode=ActionMode.MUTATION,
                    step_key="stop-service",
                    target="stop-service",
                    permissions=[Permission.USER_SERVICE],
                ),
                Settings,
                Inputs,
                systemd.user_plan,
                systemd.verify_user,
                systemd.transition,
            ),
            local_action(
                Action(
                    id=DockerAction.LOGIN,
                    label="Registry login",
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
                authentication.login_plan,
                authentication.verify_login,
                authentication.login,
            ),
            local_action(
                Action(
                    id=DockerAction.LOGOUT,
                    label="Registry logout",
                    mode=ActionMode.MUTATION,
                    step_key="logout",
                    page="accounts",
                    target="logout",
                ),
                Settings,
                Registry,
                authentication.logout_plan,
                authentication.verify_logout,
                authentication.logout,
            ),
            local_action(
                Action(
                    id=DockerAction.PRUNE,
                    label="Remove one unused image",
                    mode=ActionMode.MUTATION,
                    step_key="prune",
                    target="prune",
                    permissions=[Permission.REMOVE_SELECTED],
                ),
                Settings,
                Image,
                images.prune_plan,
                images.verify_pruned,
                images.prune,
            ),
            local_action(
                Action(
                    id=DockerAction.START_SYSTEM_SERVICE,
                    label="Start system daemon",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    target="start-system-service",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.packages"),),
                    delegate="system.packages",
                ),
                Settings,
                Inputs,
                systemd.system_plan,
            ),
            local_action(
                Action(
                    id=DockerAction.STOP_SYSTEM_SERVICE,
                    label="Stop system daemon",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    target="stop-system-service",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.packages"),),
                    delegate="system.packages",
                ),
                Settings,
                Inputs,
                systemd.system_plan,
            ),
            local_action(
                Action(
                    id=LifecycleAction.CONFIGURE,
                    label="Configure rootless daemon logs",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    target="configure",
                    permissions=[Permission.USER_FILES],
                ),
                Settings,
                Daemon,
                daemon.configuration_plan,
                daemon.verify_configuration,
                daemon.configure,
            ),
            local_action(
                Action(
                    id=DockerAction.REMOVE_OWNED_CONTEXTS,
                    label="Remove owned client contexts",
                    mode=ActionMode.MUTATION,
                    step_key="remove-owned-contexts",
                    cleanup_phase="local",
                    target="remove-owned-contexts",
                    permissions=[Permission.USER_FILES],
                ),
                Settings,
                RemoveContexts,
                contexts.removal_plan,
                contexts.verify_removed,
                contexts.remove,
            ),
        ),
        capabilities={},
    )
