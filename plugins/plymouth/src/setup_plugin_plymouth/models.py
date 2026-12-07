"""Reviewed graphical boot inputs and observations."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from setup_system.sdk.plugins import ContractModel, Digest, Inputs, LifecycleAction, Plan


class UnlockPlan(ContractModel):
    description: str
    identity: Digest | None
    blockers: tuple[str, ...] = ()
    packages: tuple[str, ...] = ()


class Confirmation(Inputs):
    action: Literal[LifecycleAction.INSTALL, LifecycleAction.UPDATE, LifecycleAction.CONFIGURE]
    plan: Plan
    operation: UUID
    step_key: Literal["backup", "config"]
