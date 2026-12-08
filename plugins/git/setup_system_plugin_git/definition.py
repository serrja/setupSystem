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
from setup_system_plugin_git import actions as handlers
from setup_system_plugin_git.actions import PluginActions
from setup_system_plugin_git.configuration.settings import Settings
from setup_system_plugin_git.enums import GitAction
from setup_system_plugin_git.identities import Identity, ImportIdentity, Style, UseIdentity
from setup_system_plugin_git.keys import Probe, Revoke, Upload
from setup_system_plugin_git.local_keys import Generate, RemoveLocal
from setup_system_plugin_git.models import CleanupKeys


def definition(context: PluginContext | None = None) -> PluginDefinition:
    """Bind action services to the current extension context."""
    services = PluginActions(context)
    return PluginDefinition(
        name="Git",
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
                    id=LifecycleAction.CONFIGURE,
                    shortcut="Author identity",
                    label="Configure author identity",
                    mode=ActionMode.MUTATION,
                    step_key="configure",
                    target="configure",
                    permissions=[Permission.USER_FILES],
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
            local_action(
                Action(
                    id=GitAction.UPLOAD_KEY,
                    shortcut="SSH public key",
                    label="Upload public SSH key",
                    mode=ActionMode.MUTATION,
                    step_key="upload-key",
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
                    target="import-identity",
                    permissions=[Permission.USER_FILES],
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
                    target="use-identity",
                    permissions=[Permission.USER_FILES],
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
                    target="configure-style",
                    permissions=[Permission.USER_FILES],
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
        ),
        capabilities={},
    )
