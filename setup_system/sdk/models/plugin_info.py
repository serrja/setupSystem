from __future__ import annotations

from setup_system.sdk._validation import Inputs
from setup_system.sdk.models.action import Action


class PluginInfo(Inputs):
    plugin_id: str
    name: str
    version: str
    enabled: bool
    actions: tuple[Action, ...] | None = None
    load_error: str | None = None
