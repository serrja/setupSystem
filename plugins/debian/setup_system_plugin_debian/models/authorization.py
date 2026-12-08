from __future__ import annotations

from setup_system.sdk.plugins import (
    Inputs,
)
from setup_system_plugin_debian.models.approval import Approval


class Authorization(Inputs):
    approval: Approval
