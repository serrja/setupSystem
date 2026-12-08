from __future__ import annotations

from pydantic import BaseModel, Field


class Saved(BaseModel):
    snap: str
    revision: str
    snap_id: str = Field(alias="snap-id")
