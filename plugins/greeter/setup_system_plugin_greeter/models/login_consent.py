from __future__ import annotations

from pydantic import Field, StrictBool

from setup_system.sdk.plugins import ContractModel, Digest, FrozenMap


class LoginConsent(ContractModel):
    previous_target: str = Field(pattern=r"^[A-Za-z0-9_.@:-]{1,220}\.target$")
    intended: Digest
    manager_enabled: StrictBool | None
    observed: FrozenMap[str, Digest | None]
    deferred: tuple[str, ...]

    def verify(self, current: LoginConsent) -> None:
        if (
            current.deferred
            or self.previous_target != current.previous_target
            or self.intended != current.intended
            or (
                self.manager_enabled is not None and self.manager_enabled != current.manager_enabled
            )
            or any(
                key not in current.observed or current.observed[key] != value
                for key, value in self.observed.items()
            )
        ):
            raise ValueError("Login files changed after consent. Review a fresh plan")
