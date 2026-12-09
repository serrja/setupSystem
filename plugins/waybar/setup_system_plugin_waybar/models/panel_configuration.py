"""Document written for Waybar's native status modules."""

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class PanelConfiguration(Inputs):
    layer: str
    position: str
    height: int
    spacing: int
    modules_left: tuple[str, ...] = Field(serialization_alias="modules-left")
    modules_center: tuple[str, ...] = Field(serialization_alias="modules-center")
    modules_right: tuple[str, ...] = Field(serialization_alias="modules-right")
