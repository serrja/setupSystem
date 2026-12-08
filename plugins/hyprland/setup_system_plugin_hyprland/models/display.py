from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_hyprland.types.advertised_mode import AdvertisedMode


class Display(Inputs):
    output: str = Field(
        description="Select a display connector reported by the current compositor session.",
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$",
        json_schema_extra={"ui": {"widget": "select", "choice_provider": "outputs"}},
    )
    mode: AdvertisedMode = Field(
        description="Choose an advertised display mode for the selected connector.",
        json_schema_extra={"ui": {"widget": "select", "choice_provider": "modes"}},
    )
    x: int = Field(
        description="Set the horizontal position of this output in the desktop layout.",
        ge=-65535,
        le=65535,
        default=0,
    )
    y: int = Field(
        description="Set the vertical position of this output in the desktop layout.",
        ge=-65535,
        le=65535,
        default=0,
    )
    scale: float = Field(
        description="Set the logical display scale for this output.",
        ge=0.25,
        le=8.0,
        allow_inf_nan=False,
        default=1.0,
    )
