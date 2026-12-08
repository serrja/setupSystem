from __future__ import annotations

from setup_system.sdk.plugins import ContractModel, Digest


class UnlockPlan(ContractModel):
    description: str
    identity: Digest | None
    blockers: tuple[str, ...] = ()
    packages: tuple[str, ...] = ()
