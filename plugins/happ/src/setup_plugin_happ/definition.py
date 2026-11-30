"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_happ.actions import PluginActions
from setup_plugin_happ.enums import PluginAction
from setup_plugin_happ.models import (
    ForgetAll,
    ForgetSubscription,
    Route,
    Subscription,
    SubscriptionID,
)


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
                    label="Check Happ",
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
                    id=PluginAction.SAVE_SUBSCRIPTION,
                    label="Save subscription details",
                    mode=ActionMode.MUTATION,
                    step_key="save-subscription",
                    contract_version="2",
                    page="accounts",
                    target="save-subscription",
                    permissions=[Permission.USER_FILES],
                ),
                Subscription,
                services.plan_subscription,
                services.publication.verify,
                executor=services.publication.execute,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.IMPORT,
                    label="Import in Happ",
                    mode=ActionMode.MANUAL,
                    step_key="import",
                    contract_version="2",
                    page="accounts",
                ),
                SubscriptionID,
                services.plan_manual,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.UPDATE_SUBSCRIPTION,
                    label="Refresh in Happ",
                    mode=ActionMode.MANUAL,
                    step_key="update-subscription",
                    contract_version="2",
                    page="accounts",
                ),
                SubscriptionID,
                services.plan_manual,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.REMOVE_SUBSCRIPTION,
                    label="Remove in Happ",
                    mode=ActionMode.MANUAL,
                    step_key="remove-subscription",
                    contract_version="2",
                    page="accounts",
                ),
                SubscriptionID,
                services.plan_manual,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.EXPORT_ROUTE,
                    label="Add or move a route rule",
                    mode=ActionMode.MUTATION,
                    step_key="export-route",
                    contract_version="2",
                    target="export-route",
                    permissions=[Permission.USER_FILES],
                ),
                Route,
                services.plan_route,
                services.observe_route,
                executor=services.publication.execute,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.RECONNECT,
                    label="Reconnect in Happ",
                    mode=ActionMode.MANUAL,
                    step_key="reconnect",
                    contract_version="2",
                ),
                SubscriptionID,
                services.plan_manual,
                services.verify,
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
            ActionDefinition(
                Action(
                    id=PluginAction.START_SYSTEM_SERVICE,
                    label="Start Happ service",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    contract_version="2",
                    target="start-system-service",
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
                    id=PluginAction.STOP_SYSTEM_SERVICE,
                    label="Stop Happ service",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    contract_version="2",
                    target="stop-system-service",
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
                    id=PluginAction.FORGET_LOCAL,
                    label="Forget local subscription records",
                    mode=ActionMode.MUTATION,
                    step_key="forget-local",
                    contract_version="2",
                    target="forget-local",
                    permissions=[Permission.USER_FILES],
                ),
                ForgetSubscription,
                services.plan_removal,
                services.observe_removal,
                executor=services.execute_removal,
            ),
            ActionDefinition(
                Action(
                    id=PluginAction.FORGET_OWNED_FILES,
                    label="Forget managed subscriptions",
                    mode=ActionMode.MUTATION,
                    step_key="forget-owned-files",
                    contract_version="2",
                    cleanup_phase="local",
                    target="forget-owned-files",
                    permissions=[Permission.USER_FILES],
                ),
                ForgetAll,
                services.plan_removal,
                services.observe_removal,
                executor=services.execute_removal,
            ),
        ),
        capabilities={},
    )
