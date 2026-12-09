from __future__ import annotations

from setup_system.sdk.models.action import Action
from setup_system.sdk.models.inputs import Inputs


class PluginInfo(Inputs):
    plugin_id: str
    name: str
    version: str
    enabled: bool
    inspect_available: bool = False
    actions: tuple[Action, ...] | None = None
    load_error: str | None = None
