"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.runtime.bindings import local_action
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_docker import authentication, contexts, daemon, images
from setup_plugin_docker import services as systemd
from setup_plugin_docker.actions import PluginActions
from setup_plugin_docker.configuration import Daemon, RemoveContexts
from setup_plugin_docker.enums import DockerAction
from setup_plugin_docker.mode import DaemonMode
from setup_plugin_docker.models import Context, Image, Settings
from setup_plugin_docker.registry import Registry, SignIn


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to this worker request."""
    services = PluginActions(context)
    return PluginDefinition(
        settings_model=Settings,
        services=services,
        actions=(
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
                    id=LifecycleAction.CHECK,
                    label="Check Docker",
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
                    id=DockerAction.SETUP_MODE,
                    label="Select local daemon context",
                    mode=ActionMode.MUTATION,
                    step_key="setup-mode",
                    contract_version="2",
                    target="setup-mode",
                    permissions=[Permission.CLIENT_CONTEXT, Permission.USER_FILES],
                    supports_rollback=True,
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
                    contract_version="2",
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
                    contract_version="2",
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
                    contract_version="2",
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
                    contract_version="2",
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
                    contract_version="2",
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
                    contract_version="2",
                    target="start-system-service",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.packages", version=">=2,<3"),),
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
                    contract_version="2",
                    target="stop-system-service",
                    permissions=[Permission.ROOT],
                    requires=(Requirement(id="system.packages", version=">=2,<3"),),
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
                    contract_version="2",
                    target="configure",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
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
                    contract_version="2",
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
