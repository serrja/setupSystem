from __future__ import annotations

from setup_system.sdk.plugins import (
    Inputs,
)
from setup_system_plugin_snap.models.approval import Approval


class ApprovedChange(Inputs):
    approval: Approval
