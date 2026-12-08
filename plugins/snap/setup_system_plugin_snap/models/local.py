from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from setup_system_plugin_snap.models.native import Native


class Local(BaseModel):
    type: Literal["sync"]
    result: list[Native] = Field(max_length=4096)
