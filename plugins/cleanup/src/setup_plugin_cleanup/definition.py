"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_cleanup.actions import PluginActions
from setup_plugin_cleanup.enums import Mode
from setup_plugin_cleanup.models import Candidates, PurgeCandidates


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to this worker request."""
    services = PluginActions(context)
    return PluginDefinition(
        settings_model=PluginSettings,
        services=services,
        actions=(
            ActionDefinition(
                Action(
                    id=Mode.REMOVE,
                    label="Remove",
                    mode=ActionMode.MUTATION,
                    step_key="cleanup",
                    contract_version="2",
                    target="remove",
                    permissions=[Permission.ROOT, Permission.REMOVE_PREEXISTING],
                    requires=(Requirement(id="system.package-cleanup", version=">=2,<3"),),
                    delegate="system.package-cleanup",
                ),
                Candidates,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=Mode.PURGE,
                    label="Purge",
                    mode=ActionMode.MUTATION,
                    step_key="cleanup",
                    contract_version="2",
                    target="purge",
                    permissions=[Permission.ROOT, Permission.REMOVE_PREEXISTING],
                    requires=(Requirement(id="system.package-cleanup", version=">=2,<3"),),
                    delegate="system.package-cleanup",
                ),
                PurgeCandidates,
                services.plan,
                services.verify,
            ),
            ActionDefinition(
                Action(
                    id=Mode.AUTOREMOVE,
                    label="Autoremove",
                    mode=ActionMode.MUTATION,
                    step_key="cleanup",
                    contract_version="2",
                    target="autoremove",
                    permissions=[Permission.ROOT, Permission.REMOVE_PREEXISTING],
                    requires=(Requirement(id="system.package-cleanup", version=">=2,<3"),),
                    delegate="system.package-cleanup",
                ),
                Candidates,
                services.plan,
                services.verify,
            ),
        ),
        capabilities={},
    )
