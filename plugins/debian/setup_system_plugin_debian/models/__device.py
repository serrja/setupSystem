from __future__ import annotations

from pydantic import BaseModel, Field


class _Device(BaseModel):
    name: str = Field(min_length=1)
    kind: str = Field(alias="type")
    fstype: str | None = None
    children: tuple[_Device, ...] = ()
