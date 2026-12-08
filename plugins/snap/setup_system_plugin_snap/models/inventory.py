from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, JsonValue


class Inventory(BaseModel):
    type: Literal["sync"]
    result: list[JsonValue] = Field(max_length=8192)
