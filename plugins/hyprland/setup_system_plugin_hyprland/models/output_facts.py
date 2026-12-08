from __future__ import annotations

from pydantic import Field, StrictFloat, StrictInt

from setup_system_plugin_hyprland.models.output_status import OutputStatus


class OutputFacts(OutputStatus):
    name: str
    width: StrictInt = Field(gt=0)
    height: StrictInt = Field(gt=0)
    refresh: StrictFloat = Field(alias="refreshRate", gt=0)
    modes: tuple[str, ...] = Field(alias="availableModes")
    scale: StrictFloat
    x: StrictInt
    y: StrictInt
