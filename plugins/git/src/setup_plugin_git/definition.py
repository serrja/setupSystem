"""Compose the installed handlers and their public action contracts."""

from setup_system_sdk.contracts.common import Inputs
from setup_system_sdk.contracts.enums.lifecycle import LifecycleAction
from setup_system_sdk.contracts.enums.operation import ActionMode
from setup_system_sdk.contracts.enums.permissions import Permission
from setup_system_sdk.contracts.manifests import Action, Requirement
from setup_system_sdk.runtime.bindings import local_action
from setup_system_sdk.runtime.context import PluginContext
from setup_system_sdk.runtime.registry import ActionDefinition, PluginDefinition

from setup_plugin_git import actions as handlers
from setup_plugin_git.actions import PluginActions
from setup_plugin_git.enums import GitAction
from setup_plugin_git.identities import Identity, ImportIdentity, Style, UseIdentity
from setup_plugin_git.keys import Probe, Revoke, Upload
from setup_plugin_git.local_keys import Generate, RemoveLocal
from setup_plugin_git.models import CleanupKeys, RetiredPackage, Settings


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
                    id=LifecycleAction.CONFIGURE,
                    shortcut="Author identity",
                    label="Configure author identity",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    contract_version="2",
                    target="configure",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
                ),
                Settings,
                Identity,
                handlers.identity_files.plan,
                handlers.identity_files.verify,
                handlers.identity_files.execute,
            ),
            local_action(
                Action(
                    id=GitAction.GENERATE_KEY,
                    label="Create an SSH key",
                    mode=ActionMode.MUTATION,
                    step_key="generate-key",
                    contract_version="2",
                    target="generate-key",
                    permissions=[Permission.ACCOUNT_KEYS],
                ),
                Settings,
                Generate,
                handlers.generate_plan,
                handlers.verify_generate,
                handlers.generate,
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
            local_action(
                Action(
                    id=GitAction.UPLOAD_KEY,
                    shortcut="SSH public key",
                    label="Upload public SSH key",
                    mode=ActionMode.MUTATION,
                    step_key="upload-key",
                    contract_version="2",
                    target="upload-key",
                    permissions=[Permission.ACCOUNT_KEYS],
                ),
                Settings,
                Upload,
                handlers.upload_plan,
                handlers.verify_upload,
                handlers.upload,
            ),
            local_action(
                Action(
                    id=GitAction.REVOKE_KEY,
                    label="Revoke owned SSH key",
                    mode=ActionMode.MUTATION,
                    step_key="revoke-key",
                    contract_version="2",
                    target="revoke-key",
                    permissions=[Permission.ACCOUNT_KEYS],
                ),
                Settings,
                Revoke,
                handlers.revoke_plan,
                handlers.verify_revoke,
                handlers.revoke,
            ),
            local_action(
                Action(
                    id=GitAction.IMPORT_IDENTITY,
                    label="Import repository identity",
                    mode=ActionMode.MUTATION,
                    step_key="import-identity",
                    contract_version="2",
                    target="import-identity",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
                ),
                Settings,
                ImportIdentity,
                handlers.imported_files.plan,
                handlers.imported_files.verify,
                handlers.imported_files.execute,
            ),
            local_action(
                Action(
                    id=GitAction.USE_IDENTITY,
                    label="Apply identity to checkout",
                    mode=ActionMode.MUTATION,
                    step_key="use-identity",
                    contract_version="2",
                    target="use-identity",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
                ),
                Settings,
                UseIdentity,
                handlers.checkout_files.plan,
                handlers.checkout_files.verify,
                handlers.checkout_files.execute,
            ),
            local_action(
                Action(
                    id=GitAction.REMOVE_OWNED_KEYS,
                    label="Revoke managed SSH keys",
                    mode=ActionMode.MUTATION,
                    step_key="remove-owned-keys",
                    contract_version="2",
                    cleanup_phase="remote",
                    target="remove-owned-keys",
                    permissions=[Permission.ACCOUNT_KEYS],
                ),
                Settings,
                CleanupKeys,
                handlers.cleanup_plan,
                handlers.verify_cleanup,
                handlers.cleanup,
            ),
            local_action(
                Action(
                    id=GitAction.CONFIGURE_STYLE,
                    label="Configure colors and aliases",
                    mode=ActionMode.MUTATION,
                    step_key="configure-style",
                    contract_version="2",
                    target="configure-style",
                    permissions=[Permission.USER_FILES],
                    supports_rollback=True,
                ),
                Settings,
                Style,
                handlers.style_files.plan,
                handlers.style_files.verify,
                handlers.style_files.execute,
            ),
            local_action(
                Action(
                    id=GitAction.VERIFY_SSH,
                    label="Verify SSH account access",
                    mode=ActionMode.READ_ONLY,
                    step_key="verify-ssh",
                    contract_version="2",
                    permissions=[Permission.ACCOUNT_KEYS],
                ),
                Settings,
                Probe,
                handlers.probe_plan,
            ),
            local_action(
                Action(
                    id=GitAction.REMOVE_LOCAL_KEYS,
                    label="Remove managed local SSH keys",
                    mode=ActionMode.MUTATION,
                    step_key="remove-local-keys",
                    contract_version="2",
                    cleanup_phase="local",
                    target="remove-local-keys",
                    permissions=[Permission.ACCOUNT_KEYS],
                ),
                Settings,
                RemoveLocal,
                handlers.remove_files_plan,
                handlers.verify_remove_files,
                handlers.remove_files,
            ),
            ActionDefinition(
                Action(
                    id=GitAction.REMOVE_RETIRED,
                    label="Remove one formerly managed package",
                    mode=ActionMode.MUTATION,
                    step_key="packages",
                    contract_version="2",
                    target="remove-retired-package",
                    permissions=[Permission.ROOT],
                    description=(
                        "Migrate a package installed by a previous Git plugin. Review the "
                        "selected package and its exact removal before installing from the "
                        "new plugin."
                    ),
                    requires=(Requirement(id="system.packages", version=">=2,<3"),),
                    delegate="system.packages",
                ),
                RetiredPackage,
                services.plan,
                services.verify,
            ),
        ),
        capabilities={},
    )
