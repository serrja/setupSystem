from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs


class Location(Inputs):
    helper: str = Field(max_length=128)
    inline: bool
