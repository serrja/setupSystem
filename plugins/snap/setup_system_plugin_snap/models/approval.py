from __future__ import annotations

from setup_system.sdk.plugins import (
    Inputs,
    Plan,
)
from setup_system_plugin_snap.catalog import Selection
from setup_system_plugin_snap.enums import SnapAction


class Approval(Inputs):
    action: SnapAction
    selection: Selection
    plan: Plan
