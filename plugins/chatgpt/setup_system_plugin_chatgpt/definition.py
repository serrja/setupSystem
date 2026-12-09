"""Register the package installation backed by the selected system provider."""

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
)
from setup_system_plugin_chatgpt.configuration.settings import Settings


def definition(context: PluginContext | None = None) -> PluginDefinition:
    return PluginDefinition(
        name="ChatGPT",
        settings_model=Settings,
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
            ),
        ),
    )
