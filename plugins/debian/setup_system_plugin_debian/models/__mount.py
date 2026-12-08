from __future__ import annotations

from pydantic import BaseModel, Field


class _Mount(BaseModel):
    source: str
    filesystem: str = Field(alias="fstype")
