from __future__ import annotations

from pydantic import Field, StrictFloat, StrictInt

from setup_system.sdk.plugins import ContractModel
from setup_system_plugin_hyprland.types.advertised_mode import AdvertisedMode


class MonitorLayout(ContractModel):
    output: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$")
    mode: AdvertisedMode
    scale: StrictFloat = Field(default=1, ge=0.25, le=8, allow_inf_nan=False)
    x: StrictInt = Field(default=0, ge=-65535, le=65535)
    y: StrictInt = Field(default=0, ge=-65535, le=65535)

    def rule(self) -> str:
        """All string values have a closed ASCII grammar at the settings boundary."""
        return (
            f'hl.monitor({{ output = "{self.output}", mode = "{self.mode}", '
            f'position = "{self.x}x{self.y}", scale = {self.scale} }})'
        )
