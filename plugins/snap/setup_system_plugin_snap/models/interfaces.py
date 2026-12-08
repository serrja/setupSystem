from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from setup_system_plugin_snap.models.connections import Connections


class Interfaces(BaseModel):
    type: Literal["sync"]
    result: Connections
