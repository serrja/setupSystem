from __future__ import annotations

from typing import Literal

from setup_system_debian_platform.packages import ServiceAction

from setup_system.sdk.plugins import (
    Identifier,
    Inputs,
    LifecycleAction,
    Plan,
)


class Approval(Inputs):
    plugin_id: Identifier
    action_id: (
        Literal[LifecycleAction.INSTALL, LifecycleAction.UPDATE, LifecycleAction.UNINSTALL]
        | ServiceAction
    )
    plan: Plan
