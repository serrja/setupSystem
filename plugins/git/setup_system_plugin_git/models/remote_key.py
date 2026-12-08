from __future__ import annotations

from pydantic import BaseModel, Field


class RemoteKey(BaseModel):
    id: int = Field(gt=0)
    key: str = Field(max_length=16384)
