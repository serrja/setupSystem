from __future__ import annotations

from pydantic import ConfigDict, Field, StrictBool

from setup_system.sdk.plugins import ContractModel


class OutputStatus(ContractModel):
    # hyprctl also returns hardware and renderer metadata outside the workstation contract.
    model_config = ConfigDict(extra="ignore")
    disabled: StrictBool = False
    mirror: str = Field(default="none", alias="mirrorOf")
