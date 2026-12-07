"""Compose the installed handlers and their public action contracts."""

from __future__ import annotations

from setup_plugin_happ.actions import PluginActions
from setup_plugin_happ.enums import PluginAction
from setup_plugin_happ.models import (
    ForgetAll,
    ForgetSubscription,
    Route,
    Subscription,
    SubscriptionID,
)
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
)
from setup_system.sdk.settings import PluginSettings
from setup_system.sdk.system import PackageSelection


class Settings(PluginSettings):
    """Settings for this extension."""


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="Happ",
        settings_model=Settings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=LifecycleAction.CHECK,
                    label="Check Happ",
                    mode=ActionMode.READ_ONLY,
                    step_key="check",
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
                    id=PluginAction.START_SYSTEM_SERVICE,
                    label="Start Happ service",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    target="start-system-service",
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
                    id=PluginAction.STOP_SYSTEM_SERVICE,
                    label="Stop Happ service",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    target="stop-system-service",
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
                    id=PluginAction.FORGET_LOCAL,
                    label="Forget local subscription records",
                    mode=ActionMode.MUTATION,
                    step_key="forget-local",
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
