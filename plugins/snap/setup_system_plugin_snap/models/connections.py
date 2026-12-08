from __future__ import annotations

from pydantic import BaseModel, Field

from setup_system_plugin_snap.models.slot import Slot


class Connections(BaseModel):
    slots: list[Slot] = Field(max_length=4096)
