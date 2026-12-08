from __future__ import annotations

from typing import Literal
from uuid import UUID

from setup_system.sdk.plugins import Inputs, LifecycleAction, Plan


class Confirmation(Inputs):
    action: Literal[LifecycleAction.INSTALL, LifecycleAction.UPDATE, LifecycleAction.CONFIGURE]
    plan: Plan
    operation: UUID
    step_key: Literal["backup", "config"]
